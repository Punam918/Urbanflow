from __future__ import annotations

from datetime import datetime
from typing import Any, Protocol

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


class Repository(Protocol):
    async def upsert_camera(self, camera: CameraConfig, status: str = "configured") -> None: ...

    async def mark_camera_seen(self, camera_id: str, observed_at: datetime) -> None: ...

    async def save_metric(self, metric: TrafficMetric) -> None: ...

    async def save_alert(self, alert: Alert) -> None: ...

    async def save_control(self, recommendation: ControlRecommendation) -> None: ...

    async def save_forecast(self, forecast: CongestionForecast) -> None: ...

    async def save_drift(self, report: DriftReport) -> None: ...

    async def save_review_item(self, item: ReviewItem) -> None: ...

    async def save_audit(self, record: AuditRecord) -> None: ...

    async def list_cameras(self) -> list[dict[str, Any]]: ...

    async def latest_metric(self, camera_id: str | None = None) -> dict[str, Any] | None: ...

    async def metric_history(
        self,
        camera_id: str,
        minutes: int = 60,
        limit: int = 5_000,
    ) -> list[dict[str, Any]]: ...

    async def list_alerts(
        self,
        camera_id: str | None = None,
        status: AlertStatus | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]: ...

    async def update_alert_status(self, alert_id: str, status: AlertStatus) -> bool: ...

    async def latest_control(self, camera_id: str | None = None) -> dict[str, Any] | None: ...

    async def latest_forecast(self, camera_id: str | None = None) -> dict[str, Any] | None: ...

    async def list_review_items(
        self,
        status: ReviewStatus | None = ReviewStatus.PENDING,
        limit: int = 200,
    ) -> list[dict[str, Any]]: ...

    async def update_review_status(self, review_id: str, status: ReviewStatus) -> bool: ...
