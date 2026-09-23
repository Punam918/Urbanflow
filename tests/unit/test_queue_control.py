from __future__ import annotations

from datetime import UTC, datetime, timedelta

from urbanflow.analytics.lanes import LaneMap
from urbanflow.analytics.queue import QueueEstimator, QueueStat
from urbanflow.control.max_pressure import MaxPressureController
from urbanflow.domain.models import BBox, CameraConfig, TrackedObject


def _track(track_id: int, lane_id: str, x: float, y: float) -> TrackedObject:
    bbox = BBox(x1=x - 5, y1=y - 10, x2=x + 5, y2=y)
    return TrackedObject(
        track_id=track_id,
        bbox=bbox,
        label="car",
        class_id=2,
        confidence=0.9,
        image_position=(x, y),
        lane_id=lane_id,
        speed_kph=0.0,
    )


def test_uncalibrated_queue_falls_back_to_vehicle_lengths(camera: CameraConfig) -> None:
    uncalibrated = camera.model_copy(update={"calibration": None})
    lane = uncalibrated.lanes[0]
    points = lane.queue_zone
    x = sum(point[0] for point in points) / len(points)
    y = sum(point[1] for point in points) / len(points)
    lane_map = LaneMap(uncalibrated, None)
    result = QueueEstimator(lane_map).estimate([_track(1, lane.id, x, y), _track(2, lane.id, x + 1, y + 1)])
    assert result[lane.id].vehicle_count == 2
    assert result[lane.id].queue_length_m == 2 * lane.default_vehicle_length_m


def test_max_pressure_respects_min_green_then_switches(camera: CameraConfig) -> None:
    assert camera.signal is not None
    controller = MaxPressureController(camera)
    first_phase, second_phase = camera.signal.phases[:2]
    now = datetime.now(UTC)
    first_queues = {lane_id: QueueStat(lane_id, 4, 40.0, [1, 2, 3, 4]) for lane_id in first_phase.served_lanes}
    for lane_id in second_phase.served_lanes:
        first_queues[lane_id] = QueueStat(lane_id, 0, 0.0, [])
    first = controller.recommend(first_queues, now)
    assert first.recommended_phase_id == first_phase.id

    second_queues = {lane_id: QueueStat(lane_id, 0, 0.0, []) for lane_id in first_phase.served_lanes}
    for lane_id in second_phase.served_lanes:
        second_queues[lane_id] = QueueStat(lane_id, 6, 60.0, list(range(6)))
    switched = controller.recommend(
        second_queues,
        now + timedelta(seconds=first_phase.minimum_green_s + 1),
    )
    assert switched.recommended_phase_id == second_phase.id
    assert switched.simulation_only


def test_queue_does_not_treat_unknown_speed_as_stopped(camera: CameraConfig) -> None:
    lane = camera.lanes[0]
    lane_map = LaneMap(camera, None)
    x = sum(point[0] for point in lane.queue_zone) / len(lane.queue_zone)
    y = sum(point[1] for point in lane.queue_zone) / len(lane.queue_zone)
    unknown = _track(99, lane.id, x, y)
    unknown.speed_kph = None
    result = QueueEstimator(lane_map).estimate([unknown])
    assert result[lane.id].vehicle_count == 0


def test_calibrated_queue_accepts_equal_projected_distances(camera: CameraConfig) -> None:
    from urbanflow.vision.calibration import Homography

    assert camera.calibration is not None
    homography = Homography.from_config(camera.calibration)
    lane = camera.lanes[0]
    x = sum(point[0] for point in lane.queue_zone) / len(lane.queue_zone)
    y = sum(point[1] for point in lane.queue_zone) / len(lane.queue_zone)
    tracks = [_track(1, lane.id, x, y), _track(2, lane.id, x, y)]
    for track in tracks:
        track.world_position = homography.image_to_world((x, y))
    result = QueueEstimator(LaneMap(camera, homography)).estimate(tracks)[lane.id]
    assert result.vehicle_count == 2
    assert result.track_ids == [1, 2]
    assert result.queue_length_m == lane.default_vehicle_length_m
