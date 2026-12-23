"""越线计数：支持多条计数线、双向独立计数与去重。"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from .geometry import segments_intersect, side_of_line
from .tracks import TrackState

Point = tuple[float, float]


@dataclass
class CountingLine:
    """一条有向计数线。p1→p2 的左侧（叉积为正）记为 side=+1。"""

    name: str
    p1: Point
    p2: Point
    dir_from_pos: str = "正向"
    dir_from_neg: str = "反向"
    counts: dict[str, int] = field(default_factory=lambda: defaultdict(int))

    def direction_name(self, start_side: int) -> str:
        return self.dir_from_pos if start_side > 0 else self.dir_from_neg


@dataclass
class CrossEvent:
    frame: int
    time_s: float
    track_id: int
    cls_name: str
    line: str
    direction: str
    speed_kmh: float


class CrossingCounter:
    """检测轨迹中心点跨越计数线的行为，并按方向累计。"""

    def __init__(self, lines: list[CountingLine]):
        self.lines = lines
        self.events: list[CrossEvent] = []

    def update(self, tracks: dict[int, TrackState], frame: int, time_s: float) -> list[CrossEvent]:
        new_events: list[CrossEvent] = []
        for st in tracks.values():
            if st.prev_center is None or st.center is None:
                continue
            for line in self.lines:
                if line.name in st.counted:
                    continue
                s0 = side_of_line(line.p1, line.p2, st.prev_center)
                s1 = side_of_line(line.p1, line.p2, st.center)
                if s0 == 0 or s1 == 0 or s0 == s1:
                    continue
                if not segments_intersect(st.prev_center, st.center, line.p1, line.p2):
                    continue
                direction = line.direction_name(s0)
                line.counts[direction] += 1
                st.counted[line.name] = direction
                ev = CrossEvent(
                    frame=frame,
                    time_s=round(time_s, 3),
                    track_id=st.track_id,
                    cls_name=st.cls_name,
                    line=line.name,
                    direction=direction,
                    speed_kmh=round(st.speed_kmh, 1),
                )
                new_events.append(ev)
                self.events.append(ev)
        return new_events

    def summary(self) -> dict[str, dict[str, int]]:
        return {line.name: dict(line.counts) for line in self.lines}

    def total(self) -> int:
        return sum(sum(line.counts.values()) for line in self.lines)

    @classmethod
    def from_config(cls, cfg: list[dict]) -> "CrossingCounter":
        lines = [
            CountingLine(
                name=item["name"],
                p1=tuple(item["p1"]),
                p2=tuple(item["p2"]),
                dir_from_pos=item.get("dir_from_pos", "正向"),
                dir_from_neg=item.get("dir_from_neg", "反向"),
            )
            for item in cfg
        ]
        return cls(lines)
