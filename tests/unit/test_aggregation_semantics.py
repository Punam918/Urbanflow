from __future__ import annotations

from datetime import UTC, datetime, timedelta

from urbanflow.analytics.aggregation import TrafficAggregator
from urbanflow.analytics.lanes import LaneMap
from urbanflow.analytics.queue import QueueStat
from urbanflow.domain.models import BBox, CameraConfig, TrackedObject


def test_interval_counts_are_lane_entries_not_repeated_presence(camera: CameraConfig) -> None:
    lane_map = LaneMap(camera, None)
    lane_id = camera.lanes[0].id
    track = TrackedObject(
        track_id=1,
        bbox=BBox(x1=550, y1=500, x2=580, y2=550),
        label="car",
        class_id=2,
        confidence=0.9,
        image_position=(565, 550),
        lane_id=lane_id,
        speed_kph=10.0,
    )
    queues = {key: QueueStat(key, 0, 0.0, []) for key in lane_map.lanes}
    aggregator = TrafficAggregator(camera.id, lane_map, interval_s=1.0)
    now = datetime.now(UTC)

    assert aggregator.update([track], queues, now, 1.0, 15.0, 30.0) is None
    first = aggregator.update([track], queues, now + timedelta(seconds=1), 1.0, 15.0, 30.0)
    assert first is not None
    assert first.total_interval_count == 1
    assert next(item for item in first.lane_metrics if item.lane_id == lane_id).interval_count == 1

    second = aggregator.update(
        [track],
        queues,
        now + timedelta(seconds=2),
        1.0,
        15.0,
        30.0,
    )
    assert second is not None
    assert second.total_interval_count == 0
    assert next(item for item in second.lane_metrics if item.lane_id == lane_id).interval_count == 0
