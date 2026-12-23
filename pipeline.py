"""主流程：视频解码 → 检测跟踪 → 越线计数/测速/拥堵评估 → 可视化 → 统计报表。"""
from __future__ import annotations

import os
import shutil
import subprocess
import time
from collections import defaultdict
from dataclasses import dataclass, field

import cv2
import yaml
from ultralytics import YOLO

from .analytics import Analytics
from .congestion import CongestionAnalyzer
from .counter import CrossingCounter
from .geometry import meters_per_pixel
from .tracks import Detection, TrackTable
from .visualizer import Visualizer

COCO_VEHICLE_IDS = {"bicycle": 1, "car": 2, "motorcycle": 3, "bus": 5, "truck": 7}


@dataclass
class RunConfig:
    source: str
    weights: str
    out_dir: str
    region: list = field(default_factory=list)
    lines: list = field(default_factory=list)
    calibration: dict = field(default_factory=dict)
    classes: list = field(default_factory=lambda: ["car", "truck", "bus", "motorcycle"])
    capacity: int = 12
    free_flow_kmh: float = 70.0
    conf: float = 0.35
    iou: float = 0.5
    imgsz: int = 640
    tracker: str = "bytetrack.yaml"
    device: str = "cpu"
    max_frames: int = 0
    save_video: bool = True
    snapshot_ratio: tuple = (0.22, 0.45, 0.68, 0.92)
    ref_size: list = field(default_factory=list)

    @classmethod
    def from_yaml(cls, path: str, **overrides) -> "RunConfig":
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        kwargs = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        kwargs.update({k: v for k, v in overrides.items() if v is not None})
        return cls(**kwargs)


def _to_detections(result, names: dict, keep: set[int]) -> list[Detection]:
    out: list[Detection] = []
    boxes = result.boxes
    if boxes is None or boxes.id is None:
        return out
    xyxy = boxes.xyxy.cpu().numpy()
    ids = boxes.id.cpu().numpy().astype(int)
    clss = boxes.cls.cpu().numpy().astype(int)
    confs = boxes.conf.cpu().numpy()
    for (x1, y1, x2, y2), tid, cid, cf in zip(xyxy, ids, clss, confs):
        if int(cid) not in keep:
            continue
        out.append(Detection(
            box=(int(x1), int(y1), int(x2), int(y2)),
            cls_id=int(cid),
            cls_name=names.get(int(cid), str(cid)),
            conf=float(cf),
            track_id=int(tid),
        ))
    return out


def _open_writer(path: str, fps: float, size: tuple[int, int]):
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    return cv2.VideoWriter(path, fourcc, fps, size)


def _rescale(cfg: RunConfig, width: int, height: int, log=print) -> None:
    """配置中的坐标以 ref_size 为基准，按实际分辨率等比折算。"""
    if not cfg.ref_size or len(cfg.ref_size) != 2:
        return
    sx = width / float(cfg.ref_size[0])
    sy = height / float(cfg.ref_size[1])
    if abs(sx - 1) < 1e-6 and abs(sy - 1) < 1e-6:
        return
    sc = lambda p: [round(p[0] * sx, 2), round(p[1] * sy, 2)]
    cfg.region = [sc(p) for p in cfg.region]
    for line in cfg.lines:
        line["p1"] = sc(line["p1"])
        line["p2"] = sc(line["p2"])
    if cfg.calibration.get("p1"):
        cfg.calibration["p1"] = sc(cfg.calibration["p1"])
        cfg.calibration["p2"] = sc(cfg.calibration["p2"])
    log(f"[info] 坐标按 ref_size {cfg.ref_size} → {width}x{height} 折算 (sx={sx:.3f}, sy={sy:.3f})")


def _transcode_h264(src: str, dst: str) -> bool:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return False
    cmd = [ffmpeg, "-y", "-loglevel", "error", "-i", src, "-vcodec", "libx264",
           "-pix_fmt", "yuv420p", "-crf", "23", dst]
    try:
        subprocess.run(cmd, check=True)
        return True
    except Exception:
        return False


def run(cfg: RunConfig, log=print) -> dict:
    os.makedirs(cfg.out_dir, exist_ok=True)
    cap = cv2.VideoCapture(cfg.source)
    if not cap.isOpened():
        raise FileNotFoundError(f"无法打开视频源：{cfg.source}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    log(f"[info] 视频 {width}x{height} @ {fps:.2f}fps, 共 {total} 帧 ≈ {total / fps:.1f}s")

    _rescale(cfg, width, height, log)

    region = cfg.region or [[0.02 * width, 0.35 * height], [0.98 * width, 0.35 * height],
                            [0.98 * width, 0.99 * height], [0.02 * width, 0.99 * height]]
    cal = cfg.calibration or {}
    if cal.get("p1") and cal.get("p2"):
        m_per_px = meters_per_pixel(tuple(cal["p1"]), tuple(cal["p2"]), float(cal["length_m"]))
    else:
        m_per_px = float(cal.get("m_per_px", 0.05))
    log(f"[info] 比例尺 {m_per_px:.5f} m/px")

    model = YOLO(cfg.weights)
    names = model.names if isinstance(model.names, dict) else dict(enumerate(model.names))
    keep_ids = {COCO_VEHICLE_IDS[c] for c in cfg.classes if c in COCO_VEHICLE_IDS}

    track_table = TrackTable(fps=fps, m_per_px=m_per_px)
    counter = CrossingCounter.from_config(cfg.lines) if cfg.lines else CrossingCounter([])
    congestion = CongestionAnalyzer(region, capacity=cfg.capacity, free_flow_kmh=cfg.free_flow_kmh)
    visualizer = Visualizer(region)
    analytics = Analytics(cfg.out_dir)

    video_path = os.path.join(cfg.out_dir, "annotated.mp4")
    writer = _open_writer(video_path, fps, (width, height)) if cfg.save_video else None
    shot_dir = os.path.join(cfg.out_dir, "screenshots")
    os.makedirs(shot_dir, exist_ok=True)
    snap_targets = {int(r * (cfg.max_frames or total)) for r in cfg.snapshot_ratio}

    frame_idx = 0
    infer_ms_ema = 0.0
    class_tally: dict[str, int] = defaultdict(int)
    t_start = time.perf_counter()
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if cfg.max_frames and frame_idx >= cfg.max_frames:
            break

        t0 = time.perf_counter()
        result = model.track(frame, persist=True, classes=sorted(keep_ids), conf=cfg.conf,
                             iou=cfg.iou, imgsz=cfg.imgsz, tracker=cfg.tracker,
                             device=cfg.device, verbose=False)[0]
        infer_ms = (time.perf_counter() - t0) * 1000
        infer_ms_ema = infer_ms if frame_idx == 0 else 0.85 * infer_ms_ema + 0.15 * infer_ms

        dets = _to_detections(result, names, keep_ids)
        tracks = track_table.update(dets, frame_idx)
        for ev in counter.update(tracks, frame_idx, frame_idx / fps):
            class_tally[ev.cls_name] += 1
        metric = congestion.evaluate(track_table.active(), frame_idx, frame_idx / fps)

        canvas = visualizer.draw(frame, track_table.active(), counter, metric, frame_idx, fps,
                                 infer_ms_ema, dict(class_tally))
        if writer is not None:
            writer.write(canvas)
        if frame_idx in snap_targets:
            cv2.imwrite(os.path.join(shot_dir, f"frame_{frame_idx:05d}.jpg"), canvas,
                        [cv2.IMWRITE_JPEG_QUALITY, 92])

        frame_idx += 1
        if frame_idx % 30 == 0:
            elapsed = time.perf_counter() - t_start
            log(f"[run ] frame {frame_idx}/{cfg.max_frames or total} | "
                f"{frame_idx / elapsed:5.1f} fps | 当前车辆 {len(tracks):2d} | "
                f"累计过车 {counter.total():3d}")

    cap.release()
    if writer is not None:
        writer.release()
    proc_seconds = time.perf_counter() - t_start

    finished = list({t.track_id: t for t in track_table.flush()}.values())
    extra = {
        "处理帧数": frame_idx,
        "视频时长s": round(frame_idx / fps, 2),
        "处理耗时s": round(proc_seconds, 2),
        "处理帧率fps": round(frame_idx / max(proc_seconds, 1e-6), 2),
        "单帧推理ms": round(float(infer_ms_ema), 2),
        "比例尺m_per_px": round(m_per_px, 5),
        "跟踪轨迹数": len(finished),
        "模型": os.path.basename(cfg.weights),
        "跟踪器": cfg.tracker,
    }
    summary = analytics.summarize(counter.events, congestion.series, finished, extra)

    analytics.plot_flow_curve(counter.events, fps)
    analytics.plot_class_pie(summary)
    analytics.plot_speed_hist(finished)
    analytics.plot_congestion(congestion.series, fps)
    analytics.plot_per_minute(counter.events)
    paths = analytics.dump_tables(counter.events, congestion.series, finished, summary)

    params = {
        "视频源": os.path.basename(cfg.source),
        "检测模型": os.path.basename(cfg.weights),
        "跟踪器": cfg.tracker,
        "置信度阈值": cfg.conf,
        "IoU 阈值": cfg.iou,
        "推理尺寸": cfg.imgsz,
        "识别类别": "、".join(cfg.classes),
        "速度标定": f"{m_per_px:.5f} m/px",
        "区域设计容量": cfg.capacity,
        "自由流速度": f"{cfg.free_flow_kmh} km/h",
    }
    html = analytics.render_html(summary, params, os.path.basename(cfg.source))
    summary["产物"] = {"视频": video_path, "看板": html, **paths}

    h264 = os.path.join(cfg.out_dir, "annotated_h264.mp4")
    if cfg.save_video and _transcode_h264(video_path, h264):
        summary["产物"]["视频_h264"] = h264
        log(f"[ok  ] 已生成浏览器兼容视频 {h264}")

    with open(os.path.join(cfg.out_dir, "summary.json"), "w", encoding="utf-8") as f:
        import json
        json.dump(summary, f, ensure_ascii=False, indent=2, default=str)
    log(f"[done] {frame_idx} 帧处理完毕，过车合计 {summary['总过车数']} 辆，"
        f"平均 {summary['处理帧率fps']} fps")
    return summary
