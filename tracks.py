"""目标轨迹状态管理：登记、速度估计、生命周期维护。"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from statistics import median

Point = tuple[float, float]


@dataclass
class Detection:
    """单帧检测结果（已附带跟踪 ID）。"""

    box: tuple[int, int, int, int]
    cls_id: int
    cls_name: str
    conf: float
    track_id: int

    @property
    def center(self) -> Point:
        x1, y1, x2, y2 = self.box
        return ((x1 + x2) / 2.0, (y1 + y2) / 2.0)

    @property
    def foot(self) -> Point:
        """底边中点，更接近车辆与路面的接触点。"""
        x1, y1, x2, y2 = self.box
        return ((x1 + x2) / 2.0, float(y2))


@dataclass
class TrackState:
    """单条轨迹的累计信息，跨帧保持。"""

    track_id: int
    cls_id: int
    cls_name: str
    first_frame: int
    last_frame: int
    box: tuple[int, int, int, int]
    center: Point
    prev_center: Point | None = None
    foot: Point | None = None
    prev_foot: Point | None = None
    speed_kmh: float = 0.0
    speed_ready: bool = False
    samples: deque = field(default_factory=lambda: deque(maxlen=5))
    history: deque = field(default_factory=lambda: deque(maxlen=120))
    counted: dict[str, str] = field(default_factory=dict)

    @property
    def dwell_frames(self) -> int:
        return self.last_frame - self.first_frame + 1


class TrackTable:
    """轨迹表的增删改查，负责速度估计与过期轨迹清理。"""

    def __init__(self, fps: float, m_per_px: float, min_step_px: float = 0.8):
        self.fps = max(fps, 1e-6)
        self.m_per_px = m_per_px
        self.min_step_px = min_step_px
        self.tracks: dict[int, TrackState] = {}
        self.finished: list[TrackState] = []
        self._max_age = 15

    def update(self, detections: list[Detection], frame_idx: int) -> dict[int, TrackState]:
        for det in detections:
            st = self.tracks.get(det.track_id)
            center = det.center
            foot = det.foot
            if st is None:
                st = TrackState(
                    track_id=det.track_id,
                    cls_id=det.cls_id,
                    cls_name=det.cls_name,
                    first_frame=frame_idx,
                    last_frame=frame_idx,
                    box=det.box,
                    center=center,
                    foot=foot,
                )
                st.history.append(center)
                self.tracks[det.track_id] = st
                continue

            st.prev_center = st.center
            st.prev_foot = st.foot
            step = ((center[0] - st.center[0]) ** 2 + (center[1] - st.center[1]) ** 2) ** 0.5
            st.box = det.box
            st.center = center
            st.foot = foot
            st.last_frame = frame_idx
            st.cls_id = det.cls_id
            st.cls_name = det.cls_name
            st.history.append(center)
            self._update_speed(st, step)
        self._prune(frame_idx)
        return self.tracks

    def _update_speed(self, st: TrackState, step_px: float) -> None:
        if step_px < self.min_step_px:
            return
        inst = step_px * self.m_per_px * self.fps * 3.6
        st.samples.append(inst)
        # 中位数滤波：抑制跟踪框抖动与 ID 跳变带来的瞬时异常
        st.speed_kmh = median(st.samples) if len(st.samples) >= 3 else sum(st.samples) / len(st.samples)
        st.speed_ready = len(st.samples) >= 2

    def _prune(self, frame_idx: int) -> None:
        stale = [tid for tid, st in self.tracks.items()
                 if frame_idx - st.last_frame > self._max_age]
        for tid in stale:
            self.finished.append(self.tracks.pop(tid))

    def active(self) -> list[TrackState]:
        return list(self.tracks.values())

    def flush(self) -> list[TrackState]:
        self.finished.extend(self.tracks.values())
        self.tracks.clear()
        return self.finished
