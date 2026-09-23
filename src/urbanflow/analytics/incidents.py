from __future__ import annotations

from datetime import datetime, timedelta
from math import hypot

from urbanflow.analytics.geometry import dot, normalize, point_in_polygon
from urbanflow.analytics.lanes import LaneMap
from urbanflow.analytics.trajectories import TrajectoryStore
from urbanflow.domain.models import (
    Alert,
    AlertSeverity,
    AlertType,
    CameraConfig,
    TrackedObject,
    VEHICLE_CLASSES,
)


class IncidentDetector:
    def __init__(
        self,
        camera: CameraConfig,
        lane_map: LaneMap,
        trajectories: TrajectoryStore,
        stopped_after_s: float = 5.0,
        cooldown_s: float = 20.0,
    ) -> None:
        self.camera = camera
        self.lane_map = lane_map
        self.trajectories = trajectories
        self.stopped_after_s = stopped_after_s
        self.cooldown = timedelta(seconds=cooldown_s)
        self._stopped_since: dict[int, datetime] = {}
        self._last_alert: dict[tuple[str, str], datetime] = {}

    def detect(self, tracks: list[TrackedObject], observed_at: datetime) -> list[Alert]:
        alerts: list[Alert] = []
        alerts.extend(self._stopped_vehicle_alerts(tracks, observed_at))
        alerts.extend(self._wrong_way_alerts(tracks, observed_at))
        alerts.extend(self._pedestrian_conflict_alerts(tracks, observed_at))
        return alerts

    def _can_emit(self, alert_type: AlertType, key: str, observed_at: datetime) -> bool:
        cache_key = (alert_type.value, key)
        previous = self._last_alert.get(cache_key)
        if previous is not None and observed_at - previous < self.cooldown:
            return False
        self._last_alert[cache_key] = observed_at
        return True

    def _stopped_vehicle_alerts(
        self,
        tracks: list[TrackedObject],
        observed_at: datetime,
    ) -> list[Alert]:
        output: list[Alert] = []
        active_ids = {track.track_id for track in tracks}
        for track_id in list(self._stopped_since):
            if track_id not in active_ids:
                self._stopped_since.pop(track_id, None)
        for track in tracks:
            outside_queue = not self.lane_map.in_queue_zone(track.lane_id, track.image_position)
            stopped = (
                track.label in VEHICLE_CLASSES
                and outside_queue
                and track.speed_kph is not None
                and track.speed_kph < 1.5
            )
            if not stopped:
                self._stopped_since.pop(track.track_id, None)
                continue
            since = self._stopped_since.setdefault(track.track_id, observed_at)
            duration = (observed_at - since).total_seconds()
            if duration >= self.stopped_after_s and self._can_emit(
                AlertType.STOPPED_VEHICLE,
                str(track.track_id),
                observed_at,
            ):
                output.append(
                    Alert(
                        camera_id=self.camera.id,
                        observed_at=observed_at,
                        alert_type=AlertType.STOPPED_VEHICLE,
                        severity=AlertSeverity.WARNING,
                        title="Stopped vehicle detected",
                        description=f"Track {track.track_id} remained stationary for {duration:.1f}s.",
                        lane_id=track.lane_id,
                        track_ids=[track.track_id],
                        confidence=min(1.0, duration / (self.stopped_after_s * 2.0)),
                        details={"stationary_duration_s": duration, "speed_kph": track.speed_kph},
                    )
                )
        return output

    def _wrong_way_alerts(
        self,
        tracks: list[TrackedObject],
        observed_at: datetime,
    ) -> list[Alert]:
        output: list[Alert] = []
        for track in tracks:
            if track.label not in VEHICLE_CLASSES or track.lane_id is None:
                continue
            lane = self.lane_map.lanes.get(track.lane_id)
            displacement = self.trajectories.displacement(track.track_id, observed_at)
            if lane is None or displacement is None:
                continue
            displacement_norm = hypot(displacement[0], displacement[1])
            if displacement_norm < 1.5 or (track.speed_kph or 0.0) < 5.0:
                continue
            alignment = dot(normalize(displacement), lane.direction_world)
            if alignment < -0.45 and self._can_emit(
                AlertType.WRONG_WAY,
                str(track.track_id),
                observed_at,
            ):
                output.append(
                    Alert(
                        camera_id=self.camera.id,
                        observed_at=observed_at,
                        alert_type=AlertType.WRONG_WAY,
                        severity=AlertSeverity.CRITICAL,
                        title="Wrong-way movement",
                        description=f"Track {track.track_id} is moving against lane direction.",
                        lane_id=track.lane_id,
                        track_ids=[track.track_id],
                        confidence=min(1.0, abs(alignment)),
                        details={"direction_alignment": alignment, "speed_kph": track.speed_kph},
                    )
                )
        return output

    def _pedestrian_conflict_alerts(
        self,
        tracks: list[TrackedObject],
        observed_at: datetime,
    ) -> list[Alert]:
        output: list[Alert] = []
        pedestrians = [track for track in tracks if track.label == "person"]
        vehicles = [track for track in tracks if track.label in VEHICLE_CLASSES]
        for pedestrian in pedestrians:
            if pedestrian.world_position is None:
                continue
            for vehicle in vehicles:
                if vehicle.world_position is None:
                    continue
                if not any(
                    point_in_polygon(pedestrian.image_position, zone.polygon)
                    and point_in_polygon(vehicle.image_position, zone.polygon)
                    for zone in self.camera.conflict_zones
                ):
                    continue
                relative_position = (
                    pedestrian.world_position[0] - vehicle.world_position[0],
                    pedestrian.world_position[1] - vehicle.world_position[1],
                )
                relative_velocity = (
                    (pedestrian.velocity_mps or (0.0, 0.0))[0]
                    - (vehicle.velocity_mps or (0.0, 0.0))[0],
                    (pedestrian.velocity_mps or (0.0, 0.0))[1]
                    - (vehicle.velocity_mps or (0.0, 0.0))[1],
                )
                velocity_squared = dot(relative_velocity, relative_velocity)
                time_to_closest = 0.0
                if velocity_squared > 1e-9:
                    time_to_closest = max(
                        0.0,
                        min(3.0, -dot(relative_position, relative_velocity) / velocity_squared),
                    )
                closest = (
                    relative_position[0] + relative_velocity[0] * time_to_closest,
                    relative_position[1] + relative_velocity[1] * time_to_closest,
                )
                closest_distance = hypot(closest[0], closest[1])
                key = f"{pedestrian.track_id}:{vehicle.track_id}"
                if closest_distance < 3.0 and self._can_emit(
                    AlertType.PEDESTRIAN_CONFLICT,
                    key,
                    observed_at,
                ):
                    output.append(
                        Alert(
                            camera_id=self.camera.id,
                            observed_at=observed_at,
                            alert_type=AlertType.PEDESTRIAN_CONFLICT,
                            severity=AlertSeverity.CRITICAL,
                            title="Pedestrian conflict risk",
                            description="Predicted pedestrian-vehicle closest approach is below 3 m.",
                            lane_id=vehicle.lane_id,
                            track_ids=[pedestrian.track_id, vehicle.track_id],
                            confidence=max(0.0, min(1.0, 1.0 - closest_distance / 3.0)),
                            details={
                                "closest_distance_m": closest_distance,
                                "time_to_closest_s": time_to_closest,
                            },
                        )
                    )
        return output
