from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timedelta
from math import hypot

from urbanflow.domain.models import Point


@dataclass(frozen=True, slots=True)
class TrackSample:
    observed_at: datetime
    image_position: Point
    world_position: Point | None
    lane_id: str | None


class TrajectoryStore:
    def __init__(self, max_samples: int = 180, retention_s: float = 30.0) -> None:
        self.max_samples = max_samples
        self.retention = timedelta(seconds=retention_s)
        self._samples: dict[int, deque[TrackSample]] = defaultdict(
            lambda: deque(maxlen=max_samples)
        )
        self._first_seen: dict[int, datetime] = {}
        self._smoothed_speed_mps: dict[int, float] = {}

    def update(
        self,
        track_id: int,
        observed_at: datetime,
        image_position: Point,
        world_position: Point | None,
        lane_id: str | None,
        smoothing_alpha: float = 0.35,
    ) -> tuple[Point | None, float | None, float]:
        history = self._samples[track_id]
        self._first_seen.setdefault(track_id, observed_at)
        velocity: Point | None = None
        speed_mps: float | None = None
        if world_position is not None and history:
            reference = self._reference_sample(history, observed_at)
            if reference is not None and reference.world_position is not None:
                dt = (observed_at - reference.observed_at).total_seconds()
                if dt > 1e-6:
                    velocity = (
                        (world_position[0] - reference.world_position[0]) / dt,
                        (world_position[1] - reference.world_position[1]) / dt,
                    )
                    raw_speed = hypot(velocity[0], velocity[1])
                    previous = self._smoothed_speed_mps.get(track_id, raw_speed)
                    speed_mps = smoothing_alpha * raw_speed + (1.0 - smoothing_alpha) * previous
                    self._smoothed_speed_mps[track_id] = speed_mps
        history.append(
            TrackSample(
                observed_at=observed_at,
                image_position=image_position,
                world_position=world_position,
                lane_id=lane_id,
            )
        )
        dwell_s = max(0.0, (observed_at - self._first_seen[track_id]).total_seconds())
        self._prune(observed_at)
        return velocity, speed_mps, dwell_s

    def _reference_sample(
        self,
        history: deque[TrackSample],
        observed_at: datetime,
        minimum_dt_s: float = 0.35,
        maximum_dt_s: float = 2.0,
    ) -> TrackSample | None:
        candidates = [
            sample
            for sample in history
            if minimum_dt_s <= (observed_at - sample.observed_at).total_seconds() <= maximum_dt_s
        ]
        return candidates[0] if candidates else None

    def displacement(
        self,
        track_id: int,
        now: datetime,
        window_s: float = 1.5,
    ) -> Point | None:
        history = self._samples.get(track_id)
        if not history or len(history) < 2 or history[-1].world_position is None:
            return None
        cutoff = now - timedelta(seconds=window_s)
        reference = next(
            (sample for sample in history if sample.observed_at >= cutoff and sample.world_position),
            None,
        )
        latest = history[-1]
        if reference is None or latest.world_position is None or reference.world_position is None:
            return None
        return (
            latest.world_position[0] - reference.world_position[0],
            latest.world_position[1] - reference.world_position[1],
        )

    def lane_sequence(self, track_id: int) -> list[str]:
        history = self._samples.get(track_id, [])
        output: list[str] = []
        for sample in history:
            if sample.lane_id and (not output or output[-1] != sample.lane_id):
                output.append(sample.lane_id)
        return output

    def _prune(self, now: datetime) -> None:
        cutoff = now - self.retention
        expired = [
            track_id
            for track_id, samples in self._samples.items()
            if not samples or samples[-1].observed_at < cutoff
        ]
        for track_id in expired:
            self._samples.pop(track_id, None)
            self._first_seen.pop(track_id, None)
            self._smoothed_speed_mps.pop(track_id, None)
