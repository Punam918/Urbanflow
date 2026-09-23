from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import Any

from urbanflow.domain.models import (
    Alert,
    AlertStatus,
    AuditRecord,
    CameraConfig,
    CongestionForecast,
    ControlRecommendation,
    DriftReport,
    ReviewItem,
    ReviewStatus,
    TrafficMetric,
)


def _redact_source_uri(uri: str) -> str:
    if "://" not in uri or "@" not in uri:
        return uri
    scheme, remainder = uri.split("://", 1)
    return f"{scheme}://***@{remainder.split('@', 1)[1]}"


class MemoryRepository:
    """Process-local repository used by the zero-dependency demonstration profile."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._cameras: dict[str, dict[str, Any]] = {}
        self._metrics: list[dict[str, Any]] = []
        self._alerts: dict[str, dict[str, Any]] = {}
        self._controls: list[dict[str, Any]] = []
        self._forecasts: list[dict[str, Any]] = []
        self._drift: list[dict[str, Any]] = []
        self._review: dict[str, dict[str, Any]] = {}
        self._audit: list[dict[str, Any]] = []

    async def upsert_camera(self, camera: CameraConfig, status: str = "configured") -> None:
        async with self._lock:
            existing = self._cameras.get(camera.id, {})
            config = camera.model_dump(mode="json")
            config["source_uri"] = _redact_source_uri(camera.source_uri)
            self._cameras[camera.id] = {
                "camera_id": camera.id,
                "name": camera.name,
                "source_uri": _redact_source_uri(camera.source_uri),
                "latitude": camera.latitude,
                "longitude": camera.longitude,
                "status": status,
                "last_seen_at": existing.get("last_seen_at"),
                "config": config,
            }

    async def mark_camera_seen(self, camera_id: str, observed_at: datetime) -> None:
        async with self._lock:
            camera = self._cameras.get(camera_id)
            if camera is not None:
                camera["status"] = "online"
                camera["last_seen_at"] = observed_at.isoformat()

    async def save_metric(self, metric: TrafficMetric) -> None:
        async with self._lock:
            self._metrics.append(metric.model_dump(mode="json"))

    async def save_alert(self, alert: Alert) -> None:
        async with self._lock:
            self._alerts[alert.alert_id] = alert.model_dump(mode="json")

    async def save_control(self, recommendation: ControlRecommendation) -> None:
        async with self._lock:
            self._controls.append(recommendation.model_dump(mode="json"))

    async def save_forecast(self, forecast: CongestionForecast) -> None:
        async with self._lock:
            self._forecasts.append(forecast.model_dump(mode="json"))

    async def save_drift(self, report: DriftReport) -> None:
        async with self._lock:
            self._drift.append(report.model_dump(mode="json"))

    async def save_review_item(self, item: ReviewItem) -> None:
        async with self._lock:
            self._review[item.review_id] = item.model_dump(mode="json")

    async def save_audit(self, record: AuditRecord) -> None:
        async with self._lock:
            self._audit.append(record.model_dump(mode="json"))

    async def list_cameras(self) -> list[dict[str, Any]]:
        async with self._lock:
            return [dict(self._cameras[key]) for key in sorted(self._cameras)]

    async def latest_metric(self, camera_id: str | None = None) -> dict[str, Any] | None:
        async with self._lock:
            matches = [row for row in self._metrics if camera_id is None or row["camera_id"] == camera_id]
            return dict(matches[-1]) if matches else None

    async def metric_history(
        self,
        camera_id: str,
        minutes: int = 60,
        limit: int = 5_000,
    ) -> list[dict[str, Any]]:
        cutoff = datetime.now(UTC) - timedelta(minutes=minutes)
        async with self._lock:
            matches = []
            for row in self._metrics:
                if row["camera_id"] != camera_id:
                    continue
                observed = datetime.fromisoformat(str(row["observed_at"]).replace("Z", "+00:00"))
                if observed >= cutoff:
                    matches.append(dict(row))
            return matches[-limit:]

    async def list_alerts(
        self,
        camera_id: str | None = None,
        status: AlertStatus | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        async with self._lock:
            rows = [
                dict(row)
                for row in self._alerts.values()
                if (camera_id is None or row["camera_id"] == camera_id)
                and (status is None or row["status"] == status.value)
            ]
            rows.sort(key=lambda row: str(row["observed_at"]), reverse=True)
            return rows[:limit]

    async def update_alert_status(self, alert_id: str, status: AlertStatus) -> bool:
        async with self._lock:
            row = self._alerts.get(alert_id)
            if row is None:
                return False
            row["status"] = status.value
            return True

    async def latest_control(self, camera_id: str | None = None) -> dict[str, Any] | None:
        async with self._lock:
            matches = [row for row in self._controls if camera_id is None or row["camera_id"] == camera_id]
            return dict(matches[-1]) if matches else None

    async def latest_forecast(self, camera_id: str | None = None) -> dict[str, Any] | None:
        async with self._lock:
            matches = [row for row in self._forecasts if camera_id is None or row["camera_id"] == camera_id]
            return dict(matches[-1]) if matches else None

    async def list_review_items(
        self,
        status: ReviewStatus | None = ReviewStatus.PENDING,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        async with self._lock:
            rows = [
                dict(row)
                for row in self._review.values()
                if status is None or row["status"] == status.value
            ]
            rows.sort(key=lambda row: str(row["created_at"]), reverse=True)
            return rows[:limit]

    async def update_review_status(self, review_id: str, status: ReviewStatus) -> bool:
        async with self._lock:
            row = self._review.get(review_id)
            if row is None:
                return False
            row["status"] = status.value
            return True
