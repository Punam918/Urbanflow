from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from urbanflow.domain.frame import FramePacket
from urbanflow.domain.models import BBox, Detection, TrackerConfig
from urbanflow.vision.tracker import IoUTracker


@pytest.mark.asyncio
async def test_iou_tracker_preserves_identity() -> None:
    tracker = IoUTracker(
        TrackerConfig(backend="iou", iou_threshold=0.1, min_hits=1, max_age_frames=2)
    )
    now = datetime.now(UTC)
    frame = np.zeros((100, 100, 3), dtype=np.uint8)
    first = await tracker.update(
        [Detection(bbox=BBox(x1=10, y1=10, x2=30, y2=30), label="car", class_id=2, confidence=0.9)],
        FramePacket("camera", 1, now, frame),
    )
    second = await tracker.update(
        [Detection(bbox=BBox(x1=12, y1=11, x2=32, y2=31), label="car", class_id=2, confidence=0.88)],
        FramePacket("camera", 2, now + timedelta(milliseconds=100), frame),
    )
    assert len(first) == len(second) == 1
    assert first[0].track_id == second[0].track_id
    assert second[0].age_s == pytest.approx(0.1)
