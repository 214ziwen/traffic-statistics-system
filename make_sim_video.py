"""仿真车流生成器：从真实视频中抠取车辆目标，合成带真值标注的车流视频。

用途：公开的交通视频车流稀疏，无法充分验证计数与测速精度。本工具把真实车辆目标
（保留真实外观）按已知车道、已知车速、已知帧率贴到合成道路上，生成可与人工真值
严格对照的车流序列，用于算法定量评估。

产物：
  assets/sim_crops/*.png        车辆抠图（带羽化 alpha）
  assets/sim_traffic.mp4        1280x720 @ 25fps 仿真车流
  assets/sim_traffic_gt.csv     真值：越线帧、方向、类别、真实车速
"""
from __future__ import annotations

import csv
import os
import random

import cv2
import numpy as np
from ultralytics import YOLO

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
CROPS = os.path.join(ASSETS, "sim_crops")
WEIGHTS = os.path.join(ROOT, "weights", "yolov8n.pt")

W, H, FPS, N = 1280, 720, 25, 1000
ROAD_X0, ROAD_X1 = 170, 1110
LANES = [230, 360, 490, 620, 750, 880]
LINE_Y = 430
DIRS = [-1, -1, -1, 1, 1, 1]
M_PER_PX = 0.03                       # 仿真场景比例尺，与 configs/sim_traffic.yaml 一致
TARGET_H = {"car": 153, "bus": 200, "motorcycle": 90}
SEED = 20261223
CLASS_OF = {2: "car", 5: "bus", 3: "motorcycle"}


def extract_crops(max_per_class: int = 6) -> dict[str, list[str]]:
    """从真实视频中抠取车辆目标，返回 {类别: [png 路径]}。"""
    os.makedirs(CROPS, exist_ok=True)
    model = YOLO(WEIGHTS)
    found: dict[str, list[tuple[float, np.ndarray]]] = {"car": [], "bus": [], "motorcycle": []}

    for video in ("car-detection.mp4", "person-bicycle-car-detection.mp4"):
        path = os.path.join(ASSETS, video)
        if not os.path.exists(path):
            continue
        cap = cv2.VideoCapture(path)
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        for idx in range(0, total, 4):
            cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ok, frame = cap.read()
            if not ok:
                break
            res = model.predict(frame, conf=0.4, imgsz=640, classes=list(CLASS_OF), verbose=False)[0]
            for b in res.boxes:
                cid = int(b.cls.item())
                x1, y1, x2, y2 = [int(v) for v in b.xyxy[0].tolist()]
                bw, bh = x2 - x1, y2 - y1
                if bw < 60 or bh < 60:
                    continue
                mx, my = int(bw * 0.02), int(bh * 0.02)
                crop = frame[max(0, y1 - my):min(frame.shape[0], y2 + my),
                             max(0, x1 - mx):min(frame.shape[1], x2 + mx)].copy()
                if crop.size == 0:
                    continue
                found[CLASS_OF[cid]].append((float(b.conf.item()) * bw * bh, crop))
        cap.release()

    paths: dict[str, list[str]] = {}
    for cls, items in found.items():
        items.sort(key=lambda t: -t[0])
        picked, out = [], []
        for _, crop in items:
            h, w = crop.shape[:2]
            if any(abs(w - pw) < 0.18 * w and abs(h - ph) < 0.18 * h for pw, ph in picked):
                continue
            picked.append((w, h))
            out.append(crop)
            if len(out) >= max_per_class:
                break
        paths[cls] = []
        for i, crop in enumerate(out):
            rgba = cv2.cvtColor(crop, cv2.COLOR_BGR2BGRA)
            h, w = crop.shape[:2]
            mask = np.zeros((h, w), np.uint8)
            cv2.rectangle(mask, (int(w * 0.10), int(h * 0.06)),
                          (int(w * 0.90), int(h * 0.94)), 255, -1)
            rgba[:, :, 3] = cv2.GaussianBlur(mask, (13, 13), 0)
            p = os.path.join(CROPS, f"{cls}_{i:02d}.png")
            cv2.imwrite(p, rgba)
            paths[cls].append(p)
        print(f"[crop] {cls}: {len(out)} 个样本")
    return paths


def build_background() -> np.ndarray:
    """构造俯视六车道路面底图。"""
    rng = np.random.default_rng(SEED)
    img = np.full((H, W, 3), 58, np.uint8)
    img[:, ROAD_X0:ROAD_X1] = (72, 74, 78)
    noise = rng.normal(0, 6, (H, ROAD_X1 - ROAD_X0, 1)).astype(np.int16)
    img[:, ROAD_X0:ROAD_X1] = np.clip(
        img[:, ROAD_X0:ROAD_X1].astype(np.int16) + noise, 0, 255).astype(np.uint8)

    cv2.line(img, (ROAD_X0 + 6, 0), (ROAD_X0 + 6, H), (225, 225, 225), 4)
    cv2.line(img, (ROAD_X1 - 6, 0), (ROAD_X1 - 6, H), (225, 225, 225), 4)
    for i in range(len(LANES) - 1):
        x = (LANES[i] + LANES[i + 1]) // 2
        for y in range(0, H, 90):
            cv2.line(img, (x, y), (x, y + 45), (215, 215, 215), 3)
    mid = (LANES[2] + LANES[3]) // 2
    cv2.line(img, (mid - 5, 0), (mid - 5, H), (60, 190, 230), 3)
    cv2.line(img, (mid + 5, 0), (mid + 5, H), (60, 190, 230), 3)
    for y0, y1 in ((0, 60), (H - 60, H)):
        img[y0:y1, ROAD_X0:ROAD_X1] = (86, 96, 84)
    return img


def load_crops(paths: dict[str, list[str]]) -> dict[str, list[np.ndarray]]:
    out = {}
    for cls, plist in paths.items():
        imgs = [cv2.imread(p, cv2.IMREAD_UNCHANGED) for p in plist]
        out[cls] = [im for im in imgs if im is not None and im.shape[2] == 4]
    return out


def paste(canvas: np.ndarray, sprite: np.ndarray, cx: float, cy: float) -> None:
    sh, sw = sprite.shape[:2]
    x0, y0 = int(cx - sw / 2), int(cy - sh / 2)
    x1, y1 = x0 + sw, y0 + sh
    sak_x, sak_y = max(0, -x0), max(0, -y0)
    dx0, dy0, dx1, dy1 = max(0, x0), max(0, y0), min(W, x1), min(H, y1)
    if dx1 <= dx0 or dy1 <= dy0:
        return
    sp = sprite[sak_y:sak_y + (dy1 - dy0), sak_x:sak_x + (dx1 - dx0)]
    alpha = sp[:, :, 3:4].astype(np.float32) / 255.0
    roi = canvas[dy0:dy1, dx0:dx1].astype(np.float32)
    canvas[dy0:dy1, dx0:dx1] = (sp[:, :, :3] * alpha + roi * (1 - alpha)).astype(np.uint8)


def resize_sprite(sprite: np.ndarray, target_h: int) -> np.ndarray:
    h, w = sprite.shape[:2]
    scale = target_h / h
    return cv2.resize(sprite, (max(2, int(w * scale)), target_h), interpolation=cv2.INTER_AREA)


def main() -> None:
    paths = extract_crops()
    sprites = load_crops(paths)
    if not sprites.get("car"):
        raise RuntimeError("未抠取到车辆目标，请检查 assets 下的视频")
    sprites = {c: [resize_sprite(s, TARGET_H[c]) for s in v] for c, v in sprites.items()}
    sprites_up = sprites          # 上行/下行共用同一批外观（翻转会显著降低检测置信度）

    background = build_background()
    rng = random.Random(SEED)

    vehicles = []
    for lane_i, lane_x in enumerate(LANES):
        t = 0.0
        while t < N / FPS:
            rate = 0.35 if t < 12 else (1.15 if t < 28 else 0.45)
            t += max(rng.expovariate(rate), 1.0)     # 限制最小车头时距，避免同车道重叠
            if t >= N / FPS:
                break
            cls = "car" if rng.random() < 0.84 else ("bus" if rng.random() < 0.7 else "motorcycle")
            if not sprites.get(cls):
                cls = "car"
            pool = (sprites_up if DIRS[lane_i] < 0 else sprites)[cls]
            vehicles.append({
                "lane": lane_i,
                "x": lane_x + rng.uniform(-10, 10),
                "cls": cls,
                "sprite": rng.choice(pool),
                "speed": rng.uniform(32, 68) / 3.6,
                "spawn": t * FPS,
                "offset": rng.uniform(-60, 60),
                "gt": False,
            })

    gt_rows = []
    writer = cv2.VideoWriter(os.path.join(ASSETS, "sim_traffic.mp4"),
                             cv2.VideoWriter_fourcc(*"mp4v"), FPS, (W, H))
    for f in range(N):
        frame = background.copy()
        for v in vehicles:
            cy = center_y(v, f)
            if cy is None:
                continue
            sh = v["sprite"].shape[0]
            cv2.ellipse(frame, (int(v["x"]), int(cy + sh * 0.40)),
                        (int(sh * 0.30), max(3, int(sh * 0.08))), 0, 0, 360, (48, 48, 48), -1)
            paste(frame, v["sprite"], v["x"], cy)
            if not v["gt"] and crossed(v, cy):
                v["gt"] = True
                gt_rows.append([len(gt_rows) + 1, f, round(f / FPS, 2), v["cls"],
                                "上行" if DIRS[v["lane"]] < 0 else "下行",
                                round(v["speed"] * 3.6, 2), v["lane"]])
        writer.write(frame)
        if f % 200 == 0:
            print(f"[sim ] frame {f}/{N}  已过车 {len(gt_rows)}")
    writer.release()

    gt_path = os.path.join(ASSETS, "sim_traffic_gt.csv")
    with open(gt_path, "w", newline="", encoding="utf-8-sig") as fp:
        w = csv.writer(fp)
        w.writerow(["gt_id", "frame", "time_s", "class", "direction", "speed_kmh", "lane"])
        w.writerows(gt_rows)
    print(f"[sim ] 生成 {N} 帧，真值 {len(gt_rows)} 辆 → {gt_path}")


def center_y(v: dict, f: int) -> float | None:
    """车辆在帧 f 的中心 y 坐标，尚未进入画面时返回 None。"""
    dt = f - v["spawn"]
    if dt < 0:
        return None
    dist_px = v["speed"] / M_PER_PX * dt / FPS
    if DIRS[v["lane"]] < 0:
        return H + 200 - dist_px + v["offset"]
    return -200 + dist_px + v["offset"]


def crossed(v: dict, cy: float) -> bool:
    return cy >= LINE_Y if DIRS[v["lane"]] > 0 else cy <= LINE_Y


if __name__ == "__main__":
    main()
