from __future__ import annotations

from dataclasses import dataclass

from urbanflow.analytics.geometry import dot, normalize, point_in_polygon, polygon_area
from urbanflow.domain.models import CameraConfig, LaneConfig, Point
from urbanflow.vision.calibration import Homography


@dataclass(frozen=True, slots=True)
class LaneRuntime:
    config: LaneConfig
    polygon_area_px: float
    direction_world: Point
    stop_midpoint_world: Point
    stop_projection: float
    calibrated: bool


class LaneMap:
    def __init__(self, camera: CameraConfig, homography: Homography | None) -> None:
        self.camera = camera
        self.homography = homography
        self.lanes: dict[str, LaneRuntime] = {}
        for lane in camera.lanes:
            stop_midpoint = (
                (lane.stop_line[0][0] + lane.stop_line[1][0]) / 2.0,
                (lane.stop_line[0][1] + lane.stop_line[1][1]) / 2.0,
            )
            if homography is not None:
                stop_world = homography.image_to_world(stop_midpoint)
                direction_world = homography.direction_to_world(stop_midpoint, lane.direction_image)
                calibrated = True
            else:
                stop_world = stop_midpoint
                direction_world = normalize(lane.direction_image)
                calibrated = False
            self.lanes[lane.id] = LaneRuntime(
                config=lane,
                polygon_area_px=polygon_area(lane.polygon),
                direction_world=direction_world,
                stop_midpoint_world=stop_world,
                stop_projection=dot(stop_world, direction_world),
                calibrated=calibrated,
            )

    def assign(self, point: Point, previous_lane_id: str | None = None) -> str | None:
        if previous_lane_id:
            previous = self.lanes.get(previous_lane_id)
            if previous and point_in_polygon(point, previous.config.polygon):
                return previous_lane_id
        candidates = [
            lane
            for lane in self.lanes.values()
            if point_in_polygon(point, lane.config.polygon)
        ]
        if not candidates:
            return None
        candidates.sort(key=lambda lane: lane.polygon_area_px)
        return candidates[0].config.id

    def in_queue_zone(self, lane_id: str | None, point: Point) -> bool:
        if lane_id is None or lane_id not in self.lanes:
            return False
        return point_in_polygon(point, self.lanes[lane_id].config.queue_zone)
