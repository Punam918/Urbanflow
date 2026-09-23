from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Any

import cv2

from urbanflow.analytics.engine import AnalyticsEngine
from urbanflow.control.max_pressure import MaxPressureController
from urbanflow.domain.frame import FramePacket
from urbanflow.domain.models import AuditRecord, CameraConfig, ReviewItem, TrackedObject
from urbanflow.evaluation.latency import LatencyRecorder
from urbanflow.events.bus import EventBus
from urbanflow.events.schemas import EventType, envelope_for
from urbanflow.forecasting.baseline import OnlineCongestionForecaster
from urbanflow.ingestion.base import VideoSource
from urbanflow.ingestion.factory import create_source
from urbanflow.observability.metrics import METRICS
from urbanflow.persistence.contracts import Repository
from urbanflow.privacy.anpr import ANPRService, create_anpr_service
from urbanflow.privacy.redaction import Redactor
from urbanflow.review.service import ReviewService
from urbanflow.settings import Settings
from urbanflow.vision.detector import Detector, create_detector
from urbanflow.vision.reid import CrossCameraMatcher
from urbanflow.vision.rendering import render_overlay
from urbanflow.vision.tracker import MultiObjectTracker, create_tracker

logger = logging.getLogger(__name__)


class PipelineRunner:
    def __init__(
        self,
        settings: Settings,
        camera: CameraConfig,
        source: VideoSource,
        detector: Detector,
        tracker: MultiObjectTracker,
        event_bus: EventBus,
        repository: Repository,
        reid_matcher: CrossCameraMatcher | None = None,
        anpr_service: ANPRService | None = None,
        output_video: str | Path | None = None,
    ) -> None:
        self.settings = settings
        self.camera = camera
        self.source = source
        self.detector = detector
        self.tracker = tracker
        self.event_bus = event_bus
        self.repository = repository
        self.reid_matcher = reid_matcher
        self.anpr_service = anpr_service
        self.analytics = AnalyticsEngine(camera, metric_interval_s=settings.metrics_interval_s)
        self.redactor = Redactor(
            redact_people=camera.privacy.redact_people,
            redact_plates=camera.privacy.redact_plates,
        )
        self.review = ReviewService(
            artifact_dir=settings.artifact_dir,
            confidence_threshold=settings.review_confidence_threshold,
        )
        self.forecaster = OnlineCongestionForecaster(camera.id)
        self.controller = MaxPressureController(camera) if camera.signal else None
        self.output_video = Path(output_video) if output_video else None
        self._video_writer: cv2.VideoWriter | None = None
        self._closed = False
        self._processing_times: deque[float] = deque(maxlen=120)
        self.latency_recorder = LatencyRecorder()
        self._last_track_publish_at: datetime | None = None
        self._last_snapshot_at: datetime | None = None
        self._last_control_at: datetime | None = None
        self._last_seen_persist_at: datetime | None = None
        self._plate_tokens: dict[int, tuple[str, float]] = {}

    async def run(self, max_frames: int | None = None) -> None:
        await self.repository.upsert_camera(self.camera, status="starting")
        await self._publish(
            EventType.CAMERA_STATUS,
            {"status": "starting", "camera_id": self.camera.id},
        )
        processed = 0
        try:
            async for frame in self.source:
                if self._closed:
                    break
                await self._process_frame(frame)
                processed += 1
                if max_frames is not None and processed >= max_frames:
                    break
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("Pipeline failed", extra={"camera_id": self.camera.id})
            await self._publish(
                EventType.CAMERA_STATUS,
                {"status": "failed", "camera_id": self.camera.id, "error": str(exc)},
            )
            raise
        finally:
            await self.close()
            await self._publish(
                EventType.CAMERA_STATUS,
                {"status": "stopped", "camera_id": self.camera.id, "frames": processed},
            )

    async def _process_frame(self, frame: FramePacket) -> None:
        started = time.perf_counter()
        detections = await self.detector.detect(frame)
        tracks = await self.tracker.update(detections, frame)
        await self._annotate_plate_tokens(frame, tracks)
        now = time.perf_counter()
        self._processing_times.append(now)
        processing_fps = self._rolling_fps()
        partial_latency_ms = (now - started) * 1_000.0
        result = self.analytics.process(
            frame=frame,
            detections=detections,
            tracks=tracks,
            processing_latency_ms=partial_latency_ms,
            processing_fps=processing_fps,
        )
        if self.reid_matcher is not None:
            for track in result.tracks:
                if track.embedding:
                    track.global_id = self.reid_matcher.assign(
                        frame.camera_id,
                        track.track_id,
                        track.embedding,
                        frame.captured_at,
                    )
        total_latency_s = time.perf_counter() - started
        self.latency_recorder.add(total_latency_s * 1_000.0)
        if result.metric is not None:
            result.metric.processing_latency_ms = total_latency_s * 1_000.0

        METRICS.frames_total.labels(frame.camera_id).inc()
        METRICS.processing_latency.labels(frame.camera_id).observe(total_latency_s)
        METRICS.active_tracks.labels(frame.camera_id).set(len(result.tracks))
        METRICS.processing_fps.labels(frame.camera_id).set(processing_fps)
        for detection in detections:
            METRICS.detections_total.labels(frame.camera_id, detection.label).inc()
        for lane_id, queue in result.queues.items():
            METRICS.queue_length.labels(frame.camera_id, lane_id).set(queue.queue_length_m)
        for alert in result.alerts:
            METRICS.alerts_total.labels(
                frame.camera_id,
                alert.alert_type.value,
                alert.severity.value,
            ).inc()

        rendered = render_overlay(frame.image, self.camera, result.tracks, result.alerts)
        redacted = self.redactor.apply(rendered, result.tracks)
        await self._write_snapshot(frame, redacted)
        self._write_video(redacted)
        await self._persist_and_publish(frame, detections, result, processing_fps, redacted)

    async def _annotate_plate_tokens(
        self,
        frame: FramePacket,
        tracks: list[TrackedObject],
    ) -> None:
        if self.anpr_service is None:
            return
        for track in tracks:
            if track.label != "license_plate":
                continue
            cached = self._plate_tokens.get(track.track_id)
            if cached is not None:
                track.attributes["plate_token"] = cached[0]
                track.attributes["anpr_confidence"] = cached[1]
                continue
            result = await self.anpr_service.recognize(frame.image, track.bbox)
            if result is None:
                continue
            self._plate_tokens[track.track_id] = (result.plate_token, result.confidence)
            track.attributes["plate_token"] = result.plate_token
            track.attributes["anpr_confidence"] = result.confidence
            await self.repository.save_audit(
                AuditRecord(
                    actor="urbanflow-anpr",
                    action="plate_token_created",
                    resource_type="track",
                    resource_id=f"{frame.camera_id}:{track.track_id}",
                    details={
                        "plate_token": result.plate_token,
                        "confidence": result.confidence,
                        "normalized_length": result.normalized_length,
                    },
                )
            )

    async def _persist_and_publish(
        self,
        frame: FramePacket,
        detections: list[Any],
        result: Any,
        processing_fps: float,
        redacted_frame: Any,
    ) -> None:
        if self._last_seen_persist_at is None or (
            frame.captured_at - self._last_seen_persist_at
        ).total_seconds() >= 10.0:
            await self.repository.mark_camera_seen(frame.camera_id, frame.captured_at)
            self._last_seen_persist_at = frame.captured_at

        if self._last_track_publish_at is None or (
            frame.captured_at - self._last_track_publish_at
        ).total_seconds() >= 0.2:
            track_payload = {
                "frame_index": frame.frame_index,
                "captured_at": frame.captured_at.isoformat(),
                "processing_fps": processing_fps,
                "signal_phase": frame.metadata.get("signal_phase"),
                "tracks": [
                    track.model_dump(mode="json", exclude={"embedding"}) for track in result.tracks
                ],
            }
            await self._publish(EventType.TRACKS, track_payload)
            self._last_track_publish_at = frame.captured_at

        if result.metric is not None:
            await self.repository.save_metric(result.metric)
            await self._publish(EventType.TRAFFIC_METRIC, result.metric)
            forecast = self.forecaster.update(result.metric)
            await self.repository.save_forecast(forecast)
            await self._publish(EventType.CONGESTION_FORECAST, forecast)

        for alert in result.alerts:
            await self.repository.save_alert(alert)
            await self._publish(EventType.ALERT, alert)

        if result.drift_report is not None:
            await self.repository.save_drift(result.drift_report)
            await self._publish(EventType.DRIFT_REPORT, result.drift_report)
            METRICS.camera_quality_degraded.labels(frame.camera_id).set(
                1 if result.drift_report.degraded else 0
            )

        if self.controller is not None and (
            self._last_control_at is None
            or (frame.captured_at - self._last_control_at).total_seconds()
            >= self.camera.signal.decision_interval_s  # type: ignore[union-attr]
        ):
            recommendation = self.controller.recommend(result.queues, frame.captured_at)
            await self.repository.save_control(recommendation)
            await self._publish(EventType.CONTROL_RECOMMENDATION, recommendation)
            self._last_control_at = frame.captured_at

        review_frame = FramePacket(
            camera_id=frame.camera_id,
            frame_index=frame.frame_index,
            captured_at=frame.captured_at,
            image=redacted_frame,
            source_timestamp_s=frame.source_timestamp_s,
            metadata=frame.metadata,
        )
        review_items: list[ReviewItem] = self.review.create_from_low_confidence(
            review_frame,
            detections,
        )
        for alert in result.alerts:
            review_item = self.review.create_from_alert(review_frame, alert)
            if review_item is not None:
                review_items.append(review_item)
        for item in review_items:
            await self.repository.save_review_item(item)
            await self._publish(EventType.REVIEW_ITEM, item)

    async def _write_snapshot(self, frame: FramePacket, image: Any) -> None:
        if self._last_snapshot_at is not None and (
            frame.captured_at - self._last_snapshot_at
        ).total_seconds() < self.settings.snapshot_interval_s:
            return
        output = self.settings.artifact_dir / "snapshots" / f"{frame.camera_id}.jpg"
        temporary = output.with_name(f"{output.stem}.tmp{output.suffix}")
        await asyncio.to_thread(cv2.imwrite, str(temporary), image)
        temporary.replace(output)
        self._last_snapshot_at = frame.captured_at

    def _write_video(self, image: Any) -> None:
        if self.output_video is None:
            return
        if self._video_writer is None:
            self.output_video.parent.mkdir(parents=True, exist_ok=True)
            height, width = image.shape[:2]
            self._video_writer = cv2.VideoWriter(
                str(self.output_video),
                cv2.VideoWriter_fourcc(*"mp4v"),
                self.camera.fps_hint,
                (width, height),
            )
        self._video_writer.write(image)

    def _rolling_fps(self) -> float:
        if len(self._processing_times) < 2:
            return 0.0
        elapsed = self._processing_times[-1] - self._processing_times[0]
        return (len(self._processing_times) - 1) / elapsed if elapsed > 0 else 0.0

    async def _publish(self, event_type: EventType, payload: Any) -> None:
        try:
            await self.event_bus.publish(envelope_for(event_type, self.camera.id, payload))
        except Exception:
            METRICS.event_publish_failures.labels(self.camera.id, event_type.value).inc()
            logger.exception(
                "Failed to publish %s event",
                event_type.value,
                extra={"camera_id": self.camera.id},
            )

    async def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        await self.source.close()
        if self._video_writer is not None:
            self._video_writer.release()
            self._video_writer = None


class MultiCameraSupervisor:
    def __init__(self, runners: list[PipelineRunner]) -> None:
        self.runners = runners

    async def run(self, max_frames: int | None = None) -> None:
        async with asyncio.TaskGroup() as task_group:
            for runner in self.runners:
                task_group.create_task(runner.run(max_frames=max_frames))

    async def close(self) -> None:
        await asyncio.gather(*(runner.close() for runner in self.runners), return_exceptions=True)


def build_runner(
    settings: Settings,
    camera: CameraConfig,
    event_bus: EventBus,
    repository: Repository,
    *,
    realtime: bool = True,
    duration_s: float | None = None,
    reid_matcher: CrossCameraMatcher | None = None,
    output_video: str | Path | None = None,
) -> PipelineRunner:
    source = create_source(camera, realtime=realtime, duration_s=duration_s)
    detector = create_detector(camera.detector)
    tracker = create_tracker(camera.tracker)
    anpr_service = create_anpr_service(
        enabled=settings.anpr_enabled,
        enforcement_mode=camera.privacy.enforcement_mode,
        backend=settings.anpr_backend,
        secret=settings.anpr_hmac_key,
    )
    return PipelineRunner(
        settings=settings,
        camera=camera,
        source=source,
        detector=detector,
        tracker=tracker,
        event_bus=event_bus,
        repository=repository,
        reid_matcher=reid_matcher,
        anpr_service=anpr_service,
        output_video=output_video,
    )


async def shutdown_supervisor(supervisor: MultiCameraSupervisor | None) -> None:
    if supervisor is None:
        return
    with contextlib.suppress(Exception):
        await supervisor.close()
