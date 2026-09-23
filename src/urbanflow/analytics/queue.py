from __future__ import annotations

from dataclasses import dataclass

from urbanflow.analytics.geometry import dot
from urbanflow.analytics.lanes import LaneMap
from urbanflow.domain.models import VEHICLE_CLASSES, TrackedObject


@dataclass(frozen=True, slots=True)
class QueueStat:
    lane_id: str
    vehicle_count: int
    queue_length_m: float
    track_ids: list[int]


class QueueEstimator:
    def __init__(self, lane_map: LaneMap, stopped_threshold_kph: float = 5.0) -> None:
        self.lane_map = lane_map
        self.stopped_threshold_kph = stopped_threshold_kph

    def estimate(self, tracks: list[TrackedObject]) -> dict[str, QueueStat]:
        output: dict[str, QueueStat] = {}
        for lane_id, lane in self.lane_map.lanes.items():
            stopped = [
                track
                for track in tracks
                if track.lane_id == lane_id
                and track.label in VEHICLE_CLASSES
                and track.speed_kph is not None
                and track.speed_kph <= self.stopped_threshold_kph
                and self.lane_map.in_queue_zone(lane_id, track.image_position)
            ]
            if not stopped:
                output[lane_id] = QueueStat(lane_id, 0, 0.0, [])
                continue
            if not lane.calibrated or any(track.world_position is None for track in stopped):
                count = len(stopped)
                output[lane_id] = QueueStat(
                    lane_id,
                    count,
                    count * lane.config.default_vehicle_length_m,
                    [track.track_id for track in stopped],
                )
                continue
            distances = sorted(
                (
                    (
                        max(
                            0.0,
                            lane.stop_projection
                            - dot(track.world_position or lane.stop_midpoint_world, lane.direction_world),
                        ),
                        track,
                    )
                    for track in stopped
                ),
                key=lambda item: item[0],
            )
            cluster: list[tuple[float, TrackedObject]] = [distances[0]]
            for candidate in distances[1:]:
                if candidate[0] - cluster[-1][0] <= lane.config.max_queue_gap_m:
                    cluster.append(candidate)
                else:
                    break
            minimum_distance = cluster[0][0]
            maximum_distance = cluster[-1][0]
            queue_length = maximum_distance - minimum_distance + lane.config.default_vehicle_length_m
            output[lane_id] = QueueStat(
                lane_id=lane_id,
                vehicle_count=len(cluster),
                queue_length_m=max(0.0, queue_length),
                track_ids=[track.track_id for _, track in cluster],
            )
        return output
