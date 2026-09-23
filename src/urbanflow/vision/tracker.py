from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import numpy as np

from urbanflow.domain.frame import FramePacket
from urbanflow.domain.models import BBox, Detection, TrackedObject, TrackerConfig


class MultiObjectTracker(ABC):
    @abstractmethod
    async def update(
        self,
        detections: list[Detection],
        frame: FramePacket,
    ) -> list[TrackedObject]:
        """Associate detections and return active tracks."""


@dataclass(slots=True)
class _Track:
    track_id: int
    bbox: BBox
    label: str
    class_id: int
    confidence: float
    first_seen: datetime
    last_seen: datetime
    hits: int = 1
    misses: int = 0
    embedding: list[float] | None = None
    attributes: dict[str, Any] | None = None


class IoUTracker(MultiObjectTracker):
    """Small, deterministic fallback tracker for smoke tests and CPU demos."""

    def __init__(self, config: TrackerConfig) -> None:
        self.config = config
        self._tracks: dict[int, _Track] = {}
        self._next_id = 1

    def _match(self, detections: list[Detection]) -> tuple[list[tuple[int, int]], set[int], set[int]]:
        candidates: list[tuple[float, int, int]] = []
        track_ids = list(self._tracks)
        for track_index, track_id in enumerate(track_ids):
            track = self._tracks[track_id]
            for detection_index, detection in enumerate(detections):
                if track.label != detection.label:
                    continue
                iou = track.bbox.iou(detection.bbox)
                if iou >= self.config.iou_threshold:
                    candidates.append((iou, track_index, detection_index))
        candidates.sort(reverse=True)
        used_tracks: set[int] = set()
        used_detections: set[int] = set()
        matches: list[tuple[int, int]] = []
        for _, track_index, detection_index in candidates:
            if track_index in used_tracks or detection_index in used_detections:
                continue
            used_tracks.add(track_index)
            used_detections.add(detection_index)
            matches.append((track_ids[track_index], detection_index))
        unmatched_tracks = set(track_ids) - {track_id for track_id, _ in matches}
        unmatched_detections = set(range(len(detections))) - used_detections
        return matches, unmatched_tracks, unmatched_detections

    async def update(
        self,
        detections: list[Detection],
        frame: FramePacket,
    ) -> list[TrackedObject]:
        matches, unmatched_tracks, unmatched_detections = self._match(detections)
        matched_track_ids: set[int] = set()
        for track_id, detection_index in matches:
            detection = detections[detection_index]
            track = self._tracks[track_id]
            track.bbox = detection.bbox
            track.label = detection.label
            track.class_id = detection.class_id
            track.confidence = detection.confidence
            track.last_seen = frame.captured_at
            track.hits += 1
            track.misses = 0
            track.embedding = detection.embedding
            track.attributes = detection.attributes
            matched_track_ids.add(track_id)

        for track_id in unmatched_tracks:
            self._tracks[track_id].misses += 1

        for detection_index in sorted(unmatched_detections):
            detection = detections[detection_index]
            track_id = self._next_id
            self._next_id += 1
            self._tracks[track_id] = _Track(
                track_id=track_id,
                bbox=detection.bbox,
                label=detection.label,
                class_id=detection.class_id,
                confidence=detection.confidence,
                first_seen=frame.captured_at,
                last_seen=frame.captured_at,
                embedding=detection.embedding,
                attributes=detection.attributes,
            )
            matched_track_ids.add(track_id)

        expired = [
            track_id
            for track_id, track in self._tracks.items()
            if track.misses > self.config.max_age_frames
        ]
        for track_id in expired:
            del self._tracks[track_id]

        output: list[TrackedObject] = []
        for track_id in sorted(matched_track_ids):
            track = self._tracks[track_id]
            if track.hits < self.config.min_hits:
                continue
            age_s = max(0.0, (frame.captured_at - track.first_seen).total_seconds())
            output.append(
                TrackedObject(
                    track_id=track.track_id,
                    bbox=track.bbox,
                    label=track.label,
                    class_id=track.class_id,
                    confidence=track.confidence,
                    image_position=track.bbox.bottom_center,
                    age_s=age_s,
                    dwell_s=age_s,
                    embedding=track.embedding,
                    attributes=track.attributes or {},
                )
            )
        return output


class BoxMOTTracker(MultiObjectTracker):
    """Adapter for ByteTrack, BoT-SORT, and DeepOCSORT through BoxMOT."""

    def __init__(self, config: TrackerConfig) -> None:
        try:
            from boxmot.trackers.registry import create_tracker as boxmot_create_tracker
        except ImportError as exc:
            raise RuntimeError(
                "BoxMOT trackers require `uv sync --extra ml` or `pip install boxmot`."
            ) from exc
        kwargs = dict(config.parameters)
        kwargs.setdefault("device", config.device)
        kwargs.setdefault("half", config.half)
        if config.reid_weights:
            kwargs.setdefault("reid_weights", config.reid_weights)
        self._tracker = boxmot_create_tracker(config.backend.lower(), **kwargs)
        self._first_seen: dict[int, datetime] = {}

    def _update_sync(
        self,
        detections: list[Detection],
        frame: FramePacket,
    ) -> list[TrackedObject]:
        if detections:
            det_array = np.asarray(
                [
                    [
                        det.bbox.x1,
                        det.bbox.y1,
                        det.bbox.x2,
                        det.bbox.y2,
                        det.confidence,
                        det.class_id,
                    ]
                    for det in detections
                ],
                dtype=np.float32,
            )
        else:
            det_array = np.empty((0, 6), dtype=np.float32)
        raw_tracks = self._tracker.update(det_array, frame.image)
        rows = np.asarray(raw_tracks)
        output: list[TrackedObject] = []
        if rows.size == 0:
            return output
        if rows.ndim == 1:
            rows = rows.reshape(1, -1)
        for row in rows:
            if len(row) < 7:
                continue
            track_id = int(row[4])
            class_id = int(row[6])
            det_index = int(row[7]) if len(row) > 7 else -1
            detection = detections[det_index] if 0 <= det_index < len(detections) else None
            label = detection.label if detection else str(class_id)
            confidence = float(row[5])
            first_seen = self._first_seen.setdefault(track_id, frame.captured_at)
            age_s = max(0.0, (frame.captured_at - first_seen).total_seconds())
            bbox = BBox(x1=float(row[0]), y1=float(row[1]), x2=float(row[2]), y2=float(row[3]))
            output.append(
                TrackedObject(
                    track_id=track_id,
                    bbox=bbox,
                    label=label,
                    class_id=class_id,
                    confidence=confidence,
                    image_position=bbox.bottom_center,
                    age_s=age_s,
                    dwell_s=age_s,
                    embedding=detection.embedding if detection else None,
                    attributes=detection.attributes if detection else {},
                )
            )
        return output

    async def update(
        self,
        detections: list[Detection],
        frame: FramePacket,
    ) -> list[TrackedObject]:
        return await asyncio.to_thread(self._update_sync, detections, frame)


def create_tracker(config: TrackerConfig) -> MultiObjectTracker:
    backend = config.backend.lower()
    if backend in {"iou", "simple", "centroid"}:
        return IoUTracker(config)
    if backend in {"bytetrack", "botsort", "deepocsort", "ocsort", "strongsort"}:
        return BoxMOTTracker(config)
    raise ValueError(f"Unknown tracker backend: {config.backend}")
