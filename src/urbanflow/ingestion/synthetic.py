from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import cv2
import numpy as np

from urbanflow.domain.frame import FramePacket
from urbanflow.ingestion.base import VideoSource


@dataclass(slots=True)
class _LaneMotion:
    lane_id: str
    start: np.ndarray
    direction: np.ndarray
    stop_coordinate: float
    axis: int
    green_group: str


@dataclass(slots=True)
class _Actor:
    actor_id: int
    label: str
    lane_id: str | None
    position: np.ndarray
    direction: np.ndarray
    speed_px_s: float
    width: float
    height: float
    special: str | None = None
    stationary_until_s: float = 0.0


class SyntheticIntersectionSource(VideoSource):
    """Deterministic traffic scene used for zero-download smoke tests.

    The scene emits ground-truth detections in frame metadata. It includes queues,
    a stalled truck, a wrong-way car, and crossing pedestrians so downstream rules
    and dashboard paths can be exercised without model weights or private video.
    """

    def __init__(
        self,
        camera_id: str,
        fps: float = 15.0,
        width: int = 1280,
        height: int = 720,
        seed: int = 7,
        realtime: bool = True,
        duration_s: float | None = None,
    ) -> None:
        self.camera_id = camera_id
        self.fps = fps
        self.width = width
        self.height = height
        self.seed = seed
        self.realtime = realtime
        self.duration_s = duration_s
        self._closed = False
        self._rng = np.random.default_rng(seed)
        self._actors: list[_Actor] = []
        self._next_id = 1
        self._start_time = datetime.now(UTC)
        self._frame_index = 0
        self._spawned_stall = False
        self._spawned_wrong_way = False
        self._next_pedestrian_s = 6.0
        self._lanes = {
            "northbound_1": _LaneMotion(
                "northbound_1",
                np.array([580.0, 770.0]),
                np.array([0.0, -1.0]),
                430.0,
                1,
                "ns",
            ),
            "southbound_1": _LaneMotion(
                "southbound_1",
                np.array([700.0, -50.0]),
                np.array([0.0, 1.0]),
                290.0,
                1,
                "ns",
            ),
            "eastbound_1": _LaneMotion(
                "eastbound_1",
                np.array([-60.0, 330.0]),
                np.array([1.0, 0.0]),
                430.0,
                0,
                "ew",
            ),
            "westbound_1": _LaneMotion(
                "westbound_1",
                np.array([1340.0, 405.0]),
                np.array([-1.0, 0.0]),
                850.0,
                0,
                "ew",
            ),
        }
        self._next_spawn_s = {lane_id: self._rng.uniform(0.0, 1.0) for lane_id in self._lanes}

    def _phase(self, elapsed_s: float) -> str:
        cycle = elapsed_s % 20.0
        if cycle < 8.0:
            return "ns_green"
        if cycle < 10.0:
            return "all_red"
        if cycle < 18.0:
            return "ew_green"
        return "all_red"

    def _is_green(self, lane: _LaneMotion, phase: str) -> bool:
        return (lane.green_group == "ns" and phase == "ns_green") or (
            lane.green_group == "ew" and phase == "ew_green"
        )

    def _dimensions(self, label: str, direction: np.ndarray) -> tuple[float, float]:
        if label == "truck":
            longitudinal, lateral = 70.0, 30.0
        elif label == "bus":
            longitudinal, lateral = 78.0, 32.0
        elif label == "bicycle":
            longitudinal, lateral = 30.0, 12.0
        else:
            longitudinal, lateral = 46.0, 23.0
        if abs(direction[0]) > abs(direction[1]):
            return longitudinal, lateral
        return lateral, longitudinal

    def _spawn_vehicle(self, lane_id: str, elapsed_s: float) -> None:
        lane = self._lanes[lane_id]
        label = str(self._rng.choice(["car", "car", "car", "truck", "bus", "bicycle"]))
        width, height = self._dimensions(label, lane.direction)
        speed = float(self._rng.uniform(55.0, 85.0))
        self._actors.append(
            _Actor(
                actor_id=self._next_id,
                label=label,
                lane_id=lane_id,
                position=lane.start.copy(),
                direction=lane.direction.copy(),
                speed_px_s=speed,
                width=width,
                height=height,
            )
        )
        self._next_id += 1
        self._next_spawn_s[lane_id] = elapsed_s + float(self._rng.uniform(1.1, 2.3))

    def _spawn_specials(self, elapsed_s: float) -> None:
        if elapsed_s >= 12.0 and not self._spawned_stall:
            lane = self._lanes["eastbound_1"]
            width, height = self._dimensions("truck", lane.direction)
            self._actors.append(
                _Actor(
                    actor_id=self._next_id,
                    label="truck",
                    lane_id=lane.lane_id,
                    position=np.array([950.0, 330.0]),
                    direction=lane.direction.copy(),
                    speed_px_s=0.0,
                    width=width,
                    height=height,
                    special="stalled",
                    stationary_until_s=29.0,
                )
            )
            self._next_id += 1
            self._spawned_stall = True

        if elapsed_s >= 24.0 and not self._spawned_wrong_way:
            lane = self._lanes["eastbound_1"]
            direction = -lane.direction
            width, height = self._dimensions("car", direction)
            self._actors.append(
                _Actor(
                    actor_id=self._next_id,
                    label="car",
                    lane_id=lane.lane_id,
                    position=np.array([820.0, 330.0]),
                    direction=direction,
                    speed_px_s=62.0,
                    width=width,
                    height=height,
                    special="wrong_way",
                )
            )
            self._next_id += 1
            self._spawned_wrong_way = True

        if elapsed_s >= self._next_pedestrian_s:
            self._actors.append(
                _Actor(
                    actor_id=self._next_id,
                    label="person",
                    lane_id=None,
                    position=np.array([635.0, 230.0]),
                    direction=np.array([0.0, 1.0]),
                    speed_px_s=38.0,
                    width=14.0,
                    height=28.0,
                    special="pedestrian",
                )
            )
            self._next_id += 1
            self._next_pedestrian_s += 12.0

    def _approach_stop_position(self, actor: _Actor, lane: _LaneMotion) -> float:
        sign = lane.direction[lane.axis]
        return lane.stop_coordinate - sign * 12.0

    def _move_actors(self, elapsed_s: float, dt: float, phase: str) -> None:
        for actor in self._actors:
            if actor.special == "stalled" and elapsed_s < actor.stationary_until_s:
                continue
            if actor.special == "stalled":
                actor.speed_px_s = 45.0
            if actor.special in {"wrong_way", "pedestrian"}:
                actor.position += actor.direction * actor.speed_px_s * dt
                continue
            if actor.lane_id is None:
                continue
            lane = self._lanes[actor.lane_id]
            proposed = actor.position + actor.direction * actor.speed_px_s * dt
            if not self._is_green(lane, phase):
                current_axis = actor.position[lane.axis]
                proposed_axis = proposed[lane.axis]
                stop_axis = self._approach_stop_position(actor, lane)
                direction_axis = lane.direction[lane.axis]
                upstream = (stop_axis - current_axis) * direction_axis > 0
                crosses_stop = (proposed_axis - stop_axis) * direction_axis >= 0
                if upstream and crosses_stop:
                    proposed[lane.axis] = stop_axis
            actor.position = proposed

        self._enforce_following_gap()
        self._actors = [actor for actor in self._actors if self._inside_extended_frame(actor.position)]

    def _enforce_following_gap(self) -> None:
        for lane_id, lane in self._lanes.items():
            actors = [
                actor
                for actor in self._actors
                if actor.lane_id == lane_id and actor.special not in {"wrong_way", "stalled"}
            ]
            actors.sort(key=lambda actor: float(np.dot(actor.position - lane.start, lane.direction)), reverse=True)
            leader_progress: float | None = None
            for actor in actors:
                progress = float(np.dot(actor.position - lane.start, lane.direction))
                if leader_progress is not None:
                    maximum = leader_progress - max(actor.width, actor.height) - 18.0
                    if progress > maximum:
                        actor.position = lane.start + lane.direction * maximum
                        progress = maximum
                leader_progress = progress

    def _inside_extended_frame(self, point: np.ndarray) -> bool:
        return -150.0 <= point[0] <= self.width + 150.0 and -150.0 <= point[1] <= self.height + 150.0

    def _bbox(self, actor: _Actor) -> dict[str, float]:
        return {
            "x1": float(actor.position[0] - actor.width / 2.0),
            "y1": float(actor.position[1] - actor.height / 2.0),
            "x2": float(actor.position[0] + actor.width / 2.0),
            "y2": float(actor.position[1] + actor.height / 2.0),
        }

    def _draw(self, phase: str) -> np.ndarray:
        frame = np.full((self.height, self.width, 3), 42, dtype=np.uint8)
        cv2.rectangle(frame, (450, 0), (830, self.height), (78, 78, 78), -1)
        cv2.rectangle(frame, (0, 255), (self.width, 480), (78, 78, 78), -1)
        cv2.line(frame, (640, 0), (640, self.height), (180, 180, 180), 2)
        cv2.line(frame, (0, 367), (self.width, 367), (180, 180, 180), 2)
        for x1, y1, x2, y2 in ((535, 430, 625, 430), (655, 290, 745, 290)):
            cv2.line(frame, (x1, y1), (x2, y2), (245, 245, 245), 5)
        cv2.line(frame, (430, 295), (430, 365), (245, 245, 245), 5)
        cv2.line(frame, (850, 375), (850, 445), (245, 245, 245), 5)

        signal_colors = {
            "ns": (0, 220, 0) if phase == "ns_green" else (0, 0, 220),
            "ew": (0, 220, 0) if phase == "ew_green" else (0, 0, 220),
        }
        cv2.circle(frame, (520, 420), 12, signal_colors["ns"], -1)
        cv2.circle(frame, (820, 300), 12, signal_colors["ns"], -1)
        cv2.circle(frame, (420, 460), 12, signal_colors["ew"], -1)
        cv2.circle(frame, (860, 270), 12, signal_colors["ew"], -1)

        for actor in self._actors:
            box = self._bbox(actor)
            p1 = (int(box["x1"]), int(box["y1"]))
            p2 = (int(box["x2"]), int(box["y2"]))
            color = {
                "person": (40, 190, 255),
                "bicycle": (255, 180, 60),
                "truck": (180, 100, 255),
                "bus": (80, 220, 220),
            }.get(actor.label, (90, 180, 255))
            cv2.rectangle(frame, p1, p2, color, -1)
        cv2.putText(
            frame,
            f"Synthetic camera | phase={phase}",
            (24, 38),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (255, 255, 255),
            2,
            cv2.LINE_AA,
        )
        return frame

    def _truth(self) -> list[dict[str, Any]]:
        class_ids = {"person": 0, "bicycle": 1, "car": 2, "motorcycle": 3, "bus": 5, "truck": 7}
        truth: list[dict[str, Any]] = []
        for actor in self._actors:
            truth.append(
                {
                    "truth_id": actor.actor_id,
                    "bbox": self._bbox(actor),
                    "label": actor.label,
                    "class_id": class_ids.get(actor.label, 99),
                    "confidence": 0.99,
                    "special": actor.special,
                }
            )
        return truth

    async def _iter_frames(self) -> AsyncIterator[FramePacket]:
        frame_period = 1.0 / self.fps
        loop = asyncio.get_running_loop()
        wall_start = loop.time()
        while not self._closed:
            elapsed_s = self._frame_index * frame_period
            if self.duration_s is not None and elapsed_s >= self.duration_s:
                break
            for lane_id in self._lanes:
                if elapsed_s >= self._next_spawn_s[lane_id]:
                    self._spawn_vehicle(lane_id, elapsed_s)
            self._spawn_specials(elapsed_s)
            phase = self._phase(elapsed_s)
            self._move_actors(elapsed_s, frame_period, phase)
            image = self._draw(phase)
            captured_at = self._start_time + timedelta(seconds=elapsed_s)
            self._frame_index += 1
            yield FramePacket(
                camera_id=self.camera_id,
                frame_index=self._frame_index,
                captured_at=captured_at,
                image=image,
                source_timestamp_s=elapsed_s,
                metadata={
                    "truth_detections": self._truth(),
                    "signal_phase": phase,
                    "synthetic_seed": self.seed,
                },
            )
            if self.realtime:
                target = wall_start + self._frame_index * frame_period
                await asyncio.sleep(max(0.0, target - loop.time()))

    def __aiter__(self) -> AsyncIterator[FramePacket]:
        return self._iter_frames()

    async def close(self) -> None:
        self._closed = True
