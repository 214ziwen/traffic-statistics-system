"""图像绘制层：在 OpenCV 画布上叠加中文文本/半透明面板/圆角矩形。"""
from __future__ import annotations

import os

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

_FONT_CANDIDATES = [
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "/System/Library/Fonts/PingFang.ttc",
]

_font_path: str | None = None
for _p in _FONT_CANDIDATES:
    if os.path.exists(_p):
        _font_path = _p
        break

_cache: dict[int, ImageFont.FreeTypeFont] = {}


def get_font(size: int) -> ImageFont.FreeTypeFont | None:
    if _font_path is None:
        return None
    if size not in _cache:
        _cache[size] = ImageFont.truetype(_font_path, size)
    return _cache[size]


def text_size(s: str, size: int) -> tuple[int, int]:
    font = get_font(size)
    if font is None:
        return (len(s) * size // 2, size)
    left, top, right, bottom = font.getbbox(s)
    return (right - left, bottom - top)


class Canvas:
    """把 cv2 绘制与 PIL 文本渲染合并到一个画布上。"""

    def __init__(self, frame: np.ndarray):
        self.img = frame
        self._texts: list[tuple] = []

    # ---------- 矢量图形：直接交给 OpenCV ----------
    def polygon(self, pts, color, alpha: float = 0.25, border: int = 2) -> "Canvas":
        pts_arr = np.array(pts, dtype=np.int32)
        if alpha > 0:
            layer = self.img.copy()
            cv2.fillPoly(layer, [pts_arr], color)
            cv2.addWeighted(layer, alpha, self.img, 1 - alpha, 0, self.img)
        cv2.polylines(self.img, [pts_arr], True, color, border, cv2.LINE_AA)
        return self

    def line(self, p1, p2, color, thickness: int = 3, dash: int = 0) -> "Canvas":
        if dash <= 0:
            cv2.line(self.img, tuple(map(int, p1)), tuple(map(int, p2)), color, thickness, cv2.LINE_AA)
            return self
        p1 = np.array(p1, dtype=float)
        p2 = np.array(p2, dtype=float)
        length = float(np.linalg.norm(p2 - p1))
        if length < 1:
            return self
        unit = (p2 - p1) / length
        step = 0.0
        while step < length:
            a = p1 + unit * step
            b = p1 + unit * min(step + dash, length)
            cv2.line(self.img, tuple(map(int, a)), tuple(map(int, b)), color, thickness, cv2.LINE_AA)
            step += dash * 2
        return self

    def rect(self, x1, y1, x2, y2, color, thickness: int = 2, radius: int = 0) -> "Canvas":
        if radius > 0:
            self._round_rect((x1, y1, x2, y2), radius, color, thickness)
        else:
            cv2.rectangle(self.img, (int(x1), int(y1)), (int(x2), int(y2)), color, thickness, cv2.LINE_AA)
        return self

    def panel(self, x1, y1, x2, y2, color=(20, 20, 20), alpha: float = 0.55, radius: int = 10) -> "Canvas":
        layer = self.img.copy()
        cv2.rectangle(layer, (int(x1), int(y1)), (int(x2), int(y2)), color, -1)
        cv2.addWeighted(layer, alpha, self.img, 1 - alpha, 0, self.img)
        self._round_rect((x1, y1, x2, y2), radius, (90, 90, 90), 1)
        return self

    def _round_rect(self, box, radius: int, color, thickness: int) -> None:
        x1, y1, x2, y2 = [int(v) for v in box]
        r = max(1, min(radius, (x2 - x1) // 2, (y2 - y1) // 2))
        cv2.line(self.img, (x1 + r, y1), (x2 - r, y1), color, thickness, cv2.LINE_AA)
        cv2.line(self.img, (x1 + r, y2), (x2 - r, y2), color, thickness, cv2.LINE_AA)
        cv2.line(self.img, (x1, y1 + r), (x1, y2 - r), color, thickness, cv2.LINE_AA)
        cv2.line(self.img, (x2, y1 + r), (x2, y2 - r), color, thickness, cv2.LINE_AA)
        cv2.ellipse(self.img, (x1 + r, y1 + r), (r, r), 180, 0, 90, color, thickness, cv2.LINE_AA)
        cv2.ellipse(self.img, (x2 - r, y1 + r), (r, r), 270, 0, 90, color, thickness, cv2.LINE_AA)
        cv2.ellipse(self.img, (x1 + r, y2 - r), (r, r), 90, 0, 90, color, thickness, cv2.LINE_AA)
        cv2.ellipse(self.img, (x2 - r, y2 - r), (r, r), 0, 0, 90, color, thickness, cv2.LINE_AA)

    def circle(self, center, radius: int, color, thickness: int = -1) -> "Canvas":
        cv2.circle(self.img, (int(center[0]), int(center[1])), radius, color, thickness, cv2.LINE_AA)
        return self

    def arrow(self, p1, p2, color, thickness: int = 2) -> "Canvas":
        cv2.arrowedLine(self.img, tuple(map(int, p1)), tuple(map(int, p2)), color,
                        thickness, cv2.LINE_AA, tipLength=0.25)
        return self

    # ---------- 文本：延后到 PIL 统一绘制 ----------
    def text(self, xy, s: str, size: int = 20, color=(255, 255, 255),
             anchor: str = "lt", stroke: int = 2, bg=None) -> "Canvas":
        if bg is not None:
            w, h = text_size(s, size)
            anchor_x = {"l": 0, "m": 0.5, "r": 1.0}.get(anchor[0], 0.0)
            anchor_y = {"t": 0, "m": 0.5, "b": 1.0}.get(anchor[1], 0.0)
            bx = xy[0] - w * anchor_x - 6
            by = xy[1] - h * anchor_y - 4
            cv2.rectangle(self.img, (int(bx), int(by)), (int(bx + w + 12), int(by + h + 8)),
                          bg, -1, cv2.LINE_AA)
        self._texts.append((tuple(xy), s, size, tuple(color), anchor, stroke))
        return self

    def render(self) -> np.ndarray:
        if not self._texts:
            return self.img
        font_missing = get_font(20) is None
        if font_missing:
            for xy, s, size, color, anchor, _ in self._texts:
                cv2.putText(self.img, s.encode("ascii", "ignore").decode(), (int(xy[0]), int(xy[1])),
                            cv2.FONT_HERSHEY_SIMPLEX, size / 30.0, color, 1, cv2.LINE_AA)
            return self.img

        pil = Image.fromarray(cv2.cvtColor(self.img, cv2.COLOR_BGR2RGB))
        draw = ImageDraw.Draw(pil)
        for xy, s, size, color, anchor, stroke in self._texts:
            draw.text(xy, s, font=get_font(size), fill=color[::-1], anchor=anchor,
                      stroke_width=stroke, stroke_fill=(0, 0, 0))
        return cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)
