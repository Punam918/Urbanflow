from __future__ import annotations

import csv
from datetime import UTC, datetime, timedelta
from pathlib import Path

import cv2
import numpy as np
import pytest

from urbanflow.domain.frame import FramePacket
from urbanflow.domain.models import (
    Alert,
    AlertSeverity,
    AlertStatus,
    AlertType,
    AuditRecord,
    BBox,
    CongestionForecast,
    ControlRecommendation,
    Detection,
    DriftReport,
    ForecastPoint,
    ReviewItem,
    ReviewStatus,
    TrafficMetric,
)
from urbanflow.forecasting.ridge import RidgeAutoregressiveModel, train_from_csv
from urbanflow.persistence.memory import MemoryRepository
from urbanflow.review.service import ReviewService
from urbanflow.vision.reid import CrossCameraMatcher


def _metric(camera_id: str, observed_at: datetime) -> TrafficMetric:
    return TrafficMetric(
        camera_id=camera_id,
        observed_at=observed_at,
        interval_s=60.0,
        lane_metrics=[],
        active_tracks=4,
        total_interval_count=3,
        average_speed_kph=24.0,
        max_queue_length_m=8.0,
        processing_latency_ms=4.0,
        source_fps=15.0,
        processing_fps=40.0,
    )


@pytest.mark.asyncio
async def test_memory_repository_complete_contract(camera) -> None:
    repository = MemoryRepository()
    secured_camera = camera.model_copy(
        update={"source_uri": "rtsp://operator:secret@example.test/live"}
    )
    now = datetime.now(UTC)
    await repository.upsert_camera(secured_camera)
    await repository.mark_camera_seen(camera.id, now)
    await repository.save_metric(_metric(camera.id, now))

    alert = Alert(
        camera_id=camera.id,
        observed_at=now,
        alert_type=AlertType.WRONG_WAY,
        severity=AlertSeverity.CRITICAL,
        title="Wrong way",
        description="Test alert",
    )
    await repository.save_alert(alert)
    control = ControlRecommendation(
        camera_id=camera.id,
        intersection_id="intersection",
        observed_at=now,
        controller="test",
        current_phase_id="a",
        recommended_phase_id="b",
        recommended_green_s=20.0,
        phase_pressures={"a": 1.0, "b": 3.0},
        reason="test",
    )
    await repository.save_control(control)
    forecast = CongestionForecast(
        camera_id=camera.id,
        observed_at=now,
        model_version="test",
        points=[
            ForecastPoint(
                horizon_minutes=5,
                predicted_volume=10.0,
                predicted_queue_length_m=5.0,
                congestion_score=0.2,
            )
        ],
    )
    await repository.save_forecast(forecast)
    await repository.save_drift(
        DriftReport(
            camera_id=camera.id,
            observed_at=now,
            brightness_mean=80.0,
            blur_variance=100.0,
            dark_pixel_ratio=0.1,
            bright_pixel_ratio=0.0,
            mean_confidence=0.8,
            class_distribution={"car": 1.0},
            degraded=False,
        )
    )
    review = ReviewItem(
        camera_id=camera.id,
        created_at=now,
        reason="test",
        image_path="review.jpg",
        annotation={},
        confidence=0.4,
    )
    await repository.save_review_item(review)
    await repository.save_audit(
        AuditRecord(
            actor="tester",
            action="created",
            resource_type="test",
            resource_id="1",
        )
    )

    cameras = await repository.list_cameras()
    assert cameras[0]["source_uri"] == "rtsp://***@example.test/live"
    assert cameras[0]["status"] == "online"
    assert await repository.latest_metric(camera.id) is not None
    assert len(await repository.metric_history(camera.id, minutes=1)) == 1
    assert (await repository.latest_control(camera.id))["recommendation_id"] == control.recommendation_id
    assert (await repository.latest_forecast(camera.id))["forecast_id"] == forecast.forecast_id

    alerts = await repository.list_alerts(camera.id, AlertStatus.OPEN)
    assert [row["alert_id"] for row in alerts] == [alert.alert_id]
    assert await repository.update_alert_status(alert.alert_id, AlertStatus.ACKNOWLEDGED)
    assert not await repository.update_alert_status("missing", AlertStatus.CLOSED)
    assert len(await repository.list_alerts(status=AlertStatus.ACKNOWLEDGED)) == 1

    assert len(await repository.list_review_items()) == 1
    assert await repository.update_review_status(review.review_id, ReviewStatus.APPROVED)
    assert not await repository.update_review_status("missing", ReviewStatus.REJECTED)
    assert len(await repository.list_review_items(ReviewStatus.APPROVED)) == 1
    assert await repository.latest_metric("unknown") is None


def _write_forecast_csv(path: Path, rows: int = 120) -> None:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["timestamp", "queue_length_m"])
        writer.writeheader()
        for index in range(rows):
            writer.writerow(
                {
                    "timestamp": (start + timedelta(minutes=index)).isoformat(),
                    "queue_length_m": 10.0 + 4.0 * np.sin(index / 8.0) + index * 0.01,
                }
            )


def test_ridge_training_round_trip_and_validation(tmp_path: Path) -> None:
    data = tmp_path / "forecast.csv"
    model_path = tmp_path / "model.json"
    _write_forecast_csv(data)
    report = train_from_csv(data, model_path, "queue_length_m", lags=6)
    assert report["evaluation"]["samples_by_horizon"]["5"] > 0

    model = RidgeAutoregressiveModel.load(model_path)
    predictions = model.predict([8.0, 9.0, 10.0, 11.0, 12.0, 13.0], datetime.now(UTC))
    assert set(predictions) == {5, 10, 15}
    assert all(value >= 0.0 for value in predictions.values())
    with pytest.raises(ValueError, match="at least"):
        model.predict([1.0], datetime.now(UTC))


def test_review_service_cooldown_and_alert_paths(tmp_path: Path) -> None:
    service = ReviewService(tmp_path, confidence_threshold=0.5, cooldown_s=10.0)
    now = datetime.now(UTC)
    frame = FramePacket(
        camera_id="camera",
        frame_index=1,
        captured_at=now,
        image=np.zeros((60, 80, 3), dtype=np.uint8),
    )
    detections = [
        Detection(
            bbox=BBox(x1=5, y1=5, x2=20, y2=20),
            label="car",
            class_id=2,
            confidence=0.4,
        ),
        Detection(
            bbox=BBox(x1=25, y1=5, x2=40, y2=20),
            label="bus",
            class_id=5,
            confidence=0.9,
        ),
    ]
    items = service.create_from_low_confidence(frame, detections)
    assert len(items) == 1
    assert cv2.imread(items[0].image_path) is not None
    assert service.create_from_low_confidence(frame, detections) == []

    alert = Alert(
        camera_id="camera",
        observed_at=now,
        alert_type=AlertType.PEDESTRIAN_CONFLICT,
        severity=AlertSeverity.WARNING,
        title="Conflict",
        description="Test",
        track_ids=[1, 2],
        confidence=0.6,
    )
    review = service.create_from_alert(frame, alert)
    assert review is not None
    assert service.create_from_alert(frame, alert) is None
    high_confidence = alert.model_copy(update={"alert_id": "high", "confidence": 0.9})
    assert service.create_from_alert(frame, high_confidence) is None


def test_cross_camera_reid_matching_and_retention() -> None:
    matcher = CrossCameraMatcher(similarity_threshold=0.8, retention_s=2.0)
    now = datetime.now(UTC)
    first = matcher.assign("camera-a", 1, [1.0, 0.0, 0.0], now)
    second = matcher.assign("camera-b", 7, [0.99, 0.01, 0.0], now + timedelta(seconds=1))
    assert second == first
    assert matcher.assign("camera-a", 1, [1.0, 0.0, 0.0], now + timedelta(seconds=1)) == first
    assert matcher.assign("camera-c", 3, [0.0, 0.0, 0.0], now).startswith("local:")
    later = matcher.assign("camera-d", 9, [1.0, 0.0, 0.0], now + timedelta(seconds=10))
    assert later != first
