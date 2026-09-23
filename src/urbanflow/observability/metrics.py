from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram


class PipelineMetrics:
    def __init__(self) -> None:
        self.frames_total = Counter(
            "urbanflow_frames_total",
            "Frames read from each camera.",
            ["camera_id"],
        )
        self.detections_total = Counter(
            "urbanflow_detections_total",
            "Detections emitted by label.",
            ["camera_id", "label"],
        )
        self.alerts_total = Counter(
            "urbanflow_alerts_total",
            "Operational alerts emitted by type and severity.",
            ["camera_id", "alert_type", "severity"],
        )
        self.processing_latency = Histogram(
            "urbanflow_processing_latency_seconds",
            "End-to-end frame processing latency.",
            ["camera_id"],
            buckets=(0.01, 0.02, 0.04, 0.08, 0.16, 0.32, 0.64, 1.28, 2.56),
        )
        self.active_tracks = Gauge(
            "urbanflow_active_tracks",
            "Currently active tracks.",
            ["camera_id"],
        )
        self.processing_fps = Gauge(
            "urbanflow_processing_fps",
            "Rolling processing throughput.",
            ["camera_id"],
        )
        self.queue_length = Gauge(
            "urbanflow_queue_length_meters",
            "Estimated lane queue length.",
            ["camera_id", "lane_id"],
        )
        self.camera_quality_degraded = Gauge(
            "urbanflow_camera_quality_degraded",
            "One when the current drift report marks the camera degraded.",
            ["camera_id"],
        )
        self.event_publish_failures = Counter(
            "urbanflow_event_publish_failures_total",
            "Event publication failures.",
            ["camera_id", "event_type"],
        )


METRICS = PipelineMetrics()
