from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from urbanflow.analytics.aggregation import TrafficAggregator
from urbanflow.analytics.drift import DriftMonitor
from urbanflow.analytics.incidents import IncidentDetector
from urbanflow.analytics.lanes import LaneMap
from urbanflow.analytics.queue import QueueEstimator, QueueStat
from urbanflow.analytics.trajectories import TrajectoryStore
from urbanflow.domain.frame import FramePacket
from urbanflow.domain.models import Alert, CameraConfig, Detection, DriftReport, TrafficMetric, TrackedObject
from urbanflow.vision.calibration import Homography


@dataclass(slots=True)
class AnalyticsResult:
    tracks: list[TrackedObject]
    queues: dict[str, QueueStat]
    alerts: list[Alert]
    metric: TrafficMetric | None
    drift_report: DriftReport | None


class AnalyticsEngine:
    def __init__(
        self,
        camera: CameraConfig,
        metric_interval_s: float = 1.0,
        drift_interval_s: float = 5.0,
    ) -> None:
        self.camera = camera
        homography = Homography.from_config(camera.calibration) if camera.calibration else None
        self.homography = homography
        self.lane_map = LaneMap(camera, homography)
        self.trajectories = TrajectoryStore()
        self.queue_estimator = QueueEstimator(self.lane_map)
        self.incident_detector = IncidentDetector(camera, self.lane_map, self.trajectories)
        self.aggregator = TrafficAggregator(camera.id, self.lane_map, metric_interval_s)
        self.drift_monitor = DriftMonitor(camera.id)
        self.drift_interval_s = drift_interval_s
        self._last_drift_at: datetime | None = None
        self._track_lanes: dict[int, str] = {}

    def process(
        self,
        frame: FramePacket,
        detections: list[Detection],
        tracks: list[TrackedObject],
        processing_latency_ms: float,
        processing_fps: float,
    ) -> AnalyticsResult:
        for track in tracks:
            previous_lane = self._track_lanes.get(track.track_id)
            lane_id = self.lane_map.assign(track.image_position, previous_lane)
            track.lane_id = lane_id
            if lane_id:
                self._track_lanes[track.track_id] = lane_id
            world_position = (
                self.homography.image_to_world(track.image_position) if self.homography else None
            )
            track.world_position = world_position
            velocity, speed_mps, dwell_s = self.trajectories.update(
                track_id=track.track_id,
                observed_at=frame.captured_at,
                image_position=track.image_position,
                world_position=world_position,
                lane_id=lane_id,
            )
            track.velocity_mps = velocity
            track.speed_kph = speed_mps * 3.6 if speed_mps is not None else None
            track.dwell_s = dwell_s
            track.is_stopped = track.speed_kph is not None and track.speed_kph <= 5.0
            lane_sequence = self.trajectories.lane_sequence(track.track_id)
            if len(lane_sequence) > 1:
                track.attributes["lane_sequence"] = lane_sequence
                track.attributes["turning_movement"] = f"{lane_sequence[0]}->{lane_sequence[-1]}"

        queues = self.queue_estimator.estimate(tracks)
        alerts = self.incident_detector.detect(tracks, frame.captured_at)
        metric = self.aggregator.update(
            tracks=tracks,
            queues=queues,
            observed_at=frame.captured_at,
            processing_latency_ms=processing_latency_ms,
            source_fps=self.camera.fps_hint,
            processing_fps=processing_fps,
        )
        drift_report: DriftReport | None = None
        if self._last_drift_at is None or (
            frame.captured_at - self._last_drift_at
        ).total_seconds() >= self.drift_interval_s:
            drift_report = self.drift_monitor.inspect(frame.image, detections, frame.captured_at)
            self._last_drift_at = frame.captured_at
        return AnalyticsResult(
            tracks=tracks,
            queues=queues,
            alerts=alerts,
            metric=metric,
            drift_report=drift_report,
        )
