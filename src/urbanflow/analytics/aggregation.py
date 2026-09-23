from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime

from urbanflow.analytics.geometry import point_in_polygon
from urbanflow.analytics.lanes import LaneMap
from urbanflow.analytics.queue import QueueStat
from urbanflow.domain.models import LaneMetric, TrafficMetric, TrackedObject


class TrafficAggregator:
    def __init__(self, camera_id: str, lane_map: LaneMap, interval_s: float = 1.0) -> None:
        self.camera_id = camera_id
        self.lane_map = lane_map
        self.interval_s = interval_s
        self._interval_start: datetime | None = None
        self._seen_by_lane: dict[str, set[int]] = defaultdict(set)
        self._seen_total: set[int] = set()
        self._known_tracks: set[int] = set()
        self._last_lane_by_track: dict[int, str] = {}

    def update(
        self,
        tracks: list[TrackedObject],
        queues: dict[str, QueueStat],
        observed_at: datetime,
        processing_latency_ms: float,
        source_fps: float,
        processing_fps: float,
    ) -> TrafficMetric | None:
        if self._interval_start is None:
            self._interval_start = observed_at
        for track in tracks:
            if track.track_id not in self._known_tracks:
                self._known_tracks.add(track.track_id)
                self._seen_total.add(track.track_id)
            if track.lane_id and self._last_lane_by_track.get(track.track_id) != track.lane_id:
                self._seen_by_lane[track.lane_id].add(track.track_id)
                self._last_lane_by_track[track.track_id] = track.lane_id
        elapsed = (observed_at - self._interval_start).total_seconds()
        if elapsed < self.interval_s:
            return None

        lane_metrics: list[LaneMetric] = []
        for lane_id, lane in self.lane_map.lanes.items():
            lane_tracks = [track for track in tracks if track.lane_id == lane_id]
            speeds = [track.speed_kph for track in lane_tracks if track.speed_kph is not None]
            class_counts = Counter(track.label for track in lane_tracks)
            occupied_area = sum(
                track.bbox.area
                for track in lane_tracks
                if point_in_polygon(track.image_position, lane.config.polygon)
            )
            queue = queues[lane_id]
            lane_metrics.append(
                LaneMetric(
                    lane_id=lane_id,
                    active_tracks=len(lane_tracks),
                    interval_count=len(self._seen_by_lane[lane_id]),
                    class_counts=dict(class_counts),
                    average_speed_kph=sum(speeds) / len(speeds) if speeds else None,
                    occupancy_ratio=min(1.0, occupied_area / max(lane.polygon_area_px, 1.0)),
                    stopped_count=sum(1 for track in lane_tracks if track.is_stopped),
                    queue_length_m=queue.queue_length_m,
                    queue_vehicle_count=queue.vehicle_count,
                )
            )
        all_speeds = [track.speed_kph for track in tracks if track.speed_kph is not None]
        metric = TrafficMetric(
            camera_id=self.camera_id,
            observed_at=observed_at,
            interval_s=max(elapsed, 1e-6),
            lane_metrics=lane_metrics,
            active_tracks=len(tracks),
            total_interval_count=len(self._seen_total),
            average_speed_kph=sum(all_speeds) / len(all_speeds) if all_speeds else None,
            max_queue_length_m=max((queue.queue_length_m for queue in queues.values()), default=0.0),
            processing_latency_ms=processing_latency_ms,
            source_fps=source_fps,
            processing_fps=processing_fps,
        )
        self._interval_start = observed_at
        self._seen_by_lane.clear()
        self._seen_total.clear()
        return metric
