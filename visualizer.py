"""可视化：把检测框、轨迹、计数线、区域状态与 HUD 绘制到画面上。"""
from __future__ import annotations

import cv2
import numpy as np

from .congestion import FrameMetrics, level_color
from .counter import CrossingCounter
from .overlay import Canvas
from .tracks import TrackState

CLASS_COLORS = {
    "car": (0, 175, 255),
    "truck": (80, 220, 80),
    "bus": (255, 150, 30),
    "motorcycle": (215, 105, 255),
    "bicycle": (90, 220, 235),
}
DEFAULT_COLOR = (210, 210, 210)
CN_CLASS = {"car": "轿车", "truck": "卡车", "bus": "公交", "motorcycle": "摩托", "bicycle": "自行车"}


def class_color(name: str) -> tuple[int, int, int]:
    return CLASS_COLORS.get(name, DEFAULT_COLOR)


class Visualizer:
    def __init__(self, region: list[tuple[float, float]], show_trail: bool = True,
                 trail_len: int = 12):
        self.region = region
        self.show_trail = show_trail
        self.trail_len = trail_len

    def draw(self, frame: np.ndarray, tracks: list[TrackState], counter: CrossingCounter,
             metrics: FrameMetrics, frame_idx: int, fps: float, infer_ms: float,
             class_counts: dict[str, int] | None = None) -> np.ndarray:
        canvas = Canvas(frame)
        self._region(canvas, metrics)
        self._lines(canvas, counter)
        self._tracks(canvas, tracks, metrics)
        self._hud(canvas, counter, metrics, frame_idx, fps, infer_ms, class_counts or {})
        return canvas.render()

    def _region(self, canvas: Canvas, metrics: FrameMetrics) -> None:
        color = level_color(metrics.level)
        canvas.polygon(self.region, color, alpha=0.10, border=2)

    def _lines(self, canvas: Canvas, counter: CrossingCounter) -> None:
        for line in counter.lines:
            canvas.line(line.p1, line.p2, (0, 240, 255), thickness=3, dash=14)
            mx = (line.p1[0] + line.p2[0]) / 2
            my = (line.p1[1] + line.p2[1]) / 2
            total = sum(line.counts.values())
            canvas.text((mx, my - 14), f"{line.name} {total}", size=22,
                        color=(0, 240, 255), anchor="mb", bg=(0, 0, 0))
            parts = [f"{d}:{c}" for d, c in line.counts.items()]
            if parts:
                canvas.text((mx, my + 16), "  ".join(parts), size=18,
                            color=(230, 230, 230), anchor="mt", bg=(0, 0, 0))

    def _tracks(self, canvas: Canvas, tracks: list[TrackState], metrics: FrameMetrics) -> None:
        for st in tracks:
            color = class_color(st.cls_name)
            x1, y1, x2, y2 = st.box
            canvas.rect(x1, y1, x2, y2, color, thickness=2, radius=8)
            if self.show_trail and len(st.history) > 2:
                pts = list(st.history)[-self.trail_len:]
                for i in range(1, len(pts)):
                    thickness = max(1, int(1 + 2 * i / len(pts)))
                    canvas.line(pts[i - 1], pts[i], color, thickness=thickness)
            label = f"#{st.track_id} {CN_CLASS.get(st.cls_name, st.cls_name)}"
            if st.speed_ready:
                label += f" {st.speed_kmh:.0f}km/h"
            canvas.text((x1 + 2, y1 - 4), label, size=17, color=color, anchor="lb", bg=(15, 15, 15))
            canvas.circle(st.center, 3, (255, 255, 255))

    def _hud(self, canvas: Canvas, counter: CrossingCounter, metrics: FrameMetrics,
             frame_idx: int, fps: float, infer_ms: float, class_counts: dict[str, int]) -> None:
        h, w = canvas.img.shape[:2]
        rows: list[tuple[str, str, tuple[int, int, int]]] = []
        for line in counter.lines:
            total_line = sum(line.counts.values())
            detail = "  ".join(f"{d}{c}" for d, c in line.counts.items())
            rows.append((line.name, f"{total_line:4d}" if not detail else f"{total_line:4d}  {detail}",
                         (0, 240, 255)))
        rows.append(("合计过车", f"{counter.total():4d}", (0, 240, 255)))
        rows.append(("区域车辆", f"{metrics.in_region:4d}     {metrics.avg_speed:5.1f}km/h",
                     (235, 235, 235)))
        rows.append(("拥堵指数", f"{metrics.index:.2f}  {metrics.level}", level_color(metrics.level)))
        if class_counts:
            rows.append(("车型统计", "  ".join(
                f"{CN_CLASS.get(k, k)}{v}" for k, v in class_counts.items()), (210, 210, 210)))

        panel_w = 300
        panel_h = 78 + len(rows) * 26 + 34
        canvas.panel(16, 16, 16 + panel_w, 16 + panel_h, alpha=0.62, color=(18, 18, 18))
        canvas.text((32, 30), "SmartFlow 车流监测", size=23, color=(0, 240, 255), anchor="lt")
        canvas.text((32, 60), f"时间 {frame_idx / max(fps, 1e-6):6.1f}s   帧 {frame_idx}", size=15,
                    color=(200, 200, 200))

        y = 92
        for label, value, color in rows:
            canvas.text((32, y), label, size=16, color=(225, 225, 225))
            canvas.text((16 + panel_w - 18, y), value, size=16, color=color, anchor="rt")
            y += 26
        canvas.line((32, y - 8), (16 + panel_w - 16, y - 8), (90, 90, 90), thickness=1)
        canvas.text((32, y + 2), f"推理 {infer_ms:.0f}ms/帧", size=14, color=(170, 170, 170))

        self._gauge(canvas, metrics, w, h)

    def _gauge(self, canvas: Canvas, metrics: FrameMetrics, w: int, h: int) -> None:
        bar_w, bar_h = 300, 16
        x2 = w - 24
        x1 = x2 - bar_w
        y = h - 40
        canvas.panel(x1 - 14, y - 42, x2 + 6, y + 16, alpha=0.6, color=(18, 18, 18))
        canvas.text((x1, y - 34), "拥堵等级", size=15, color=(220, 220, 220))
        canvas.text((x2, y - 34), f"{metrics.level}  {metrics.index:.2f}", size=16,
                    color=level_color(metrics.level), anchor="rt")
        cv2.rectangle(canvas.img, (int(x1), int(y)), (int(x2), int(y + bar_h)), (60, 60, 60), -1)
        cv2.rectangle(canvas.img, (int(x1), int(y)), (int(x1 + bar_w * metrics.index), int(y + bar_h)),
                      level_color(metrics.level), -1)
        for t in (0.35, 0.6, 0.8):
            px = int(x1 + bar_w * t)
            cv2.line(canvas.img, (px, y), (px, y + bar_h), (240, 240, 240), 1)
