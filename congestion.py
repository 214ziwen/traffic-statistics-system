"""区域密度与拥堵指数评估。"""
from __future__ import annotations

from dataclasses import dataclass

from .geometry import point_in_polygon
from .tracks import TrackState

Point = tuple[float, float]

LEVELS = [
    (0.35, "畅通", (60, 180, 75)),
    (0.60, "缓行", (30, 200, 240)),
    (0.80, "拥挤", (0, 140, 255)),
    (1.01, "严重拥堵", (50, 60, 230)),
]


@dataclass
class FrameMetrics:
    frame: int
    time_s: float
    in_region: int
    density: float
    avg_speed: float
    index: float
    level: str


class CongestionAnalyzer:
    """以“区域车辆数/设计容量”和“平均车速/自由流车速”两因子加权评估拥堵。"""

    def __init__(self, region: list[Point], capacity: int = 12, free_flow_kmh: float = 70.0,
                 w_density: float = 0.6, w_speed: float = 0.4):
        self.region = [tuple(p) for p in region]
        self.capacity = max(capacity, 1)
        self.free_flow = max(free_flow_kmh, 1e-6)
        self.w_density = w_density
        self.w_speed = w_speed
        self.series: list[FrameMetrics] = []

    def evaluate(self, tracks: list[TrackState], frame: int, time_s: float) -> FrameMetrics:
        inside = [st for st in tracks if point_in_polygon(st.center, self.region)]
        speeds = [st.speed_kmh for st in inside if st.speed_ready and st.speed_kmh > 0.5]
        density = min(len(inside) / self.capacity, 1.5)
        avg_speed = sum(speeds) / len(speeds) if speeds else 0.0
        speed_ratio = min(avg_speed / self.free_flow, 1.0) if speeds else 1.0
        index = self.w_density * density + self.w_speed * (1.0 - speed_ratio)
        index = max(0.0, min(index, 1.0))
        if not inside:
            index = 0.0
        m = FrameMetrics(
            frame=frame,
            time_s=round(time_s, 3),
            in_region=len(inside),
            density=round(density, 4),
            avg_speed=round(avg_speed, 2),
            index=round(index, 4),
            level=level_of(index),
        )
        self.series.append(m)
        return m


def level_of(index: float) -> str:
    for threshold, name, _ in LEVELS:
        if index < threshold:
            return name
    return LEVELS[-1][1]


def level_color(level: str) -> tuple[int, int, int]:
    for _, name, color in LEVELS:
        if name == level:
            return color
    return (200, 200, 200)
