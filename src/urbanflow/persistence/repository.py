from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import desc, select, update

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
from urbanflow.persistence.database import Database
from urbanflow.persistence.models import (
    AlertRow,
    AuditLogRow,
    CameraRow,
    ControlRecommendationRow,
    DriftReportRow,
    ForecastRow,
    ReviewItemRow,
    TrafficMetricRow,
)


def _redact_source_uri(uri: str) -> str:
    if "://" not in uri or "@" not in uri:
        return uri
    scheme, remainder = uri.split("://", 1)
    return f"{scheme}://***@{remainder.split('@', 1)[1]}"


class UrbanFlowRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    async def upsert_camera(self, camera: CameraConfig, status: str = "configured") -> None:
        async with self.database.session() as session:
            row = await session.get(CameraRow, camera.id)
            payload = camera.model_dump(mode="json")
            payload["source_uri"] = _redact_source_uri(camera.source_uri)
            if row is None:
                session.add(
                    CameraRow(
                        camera_id=camera.id,
                        name=camera.name,
                        source_uri_redacted=_redact_source_uri(camera.source_uri),
                        latitude=camera.latitude,
                        longitude=camera.longitude,
                        status=status,
                        config=payload,
                    )
                )
            else:
                row.name = camera.name
                row.status = status
                row.latitude = camera.latitude
                row.longitude = camera.longitude
                row.config = payload

    async def mark_camera_seen(self, camera_id: str, observed_at: datetime) -> None:
        async with self.database.session() as session:
            await session.execute(
                update(CameraRow)
                .where(CameraRow.camera_id == camera_id)
                .values(status="online", last_seen_at=observed_at)
            )

    async def save_metric(self, metric: TrafficMetric) -> None:
        async with self.database.session() as session:
            session.add(
                TrafficMetricRow(
                    metric_id=metric.metric_id,
                    camera_id=metric.camera_id,
                    observed_at=metric.observed_at,
                    active_tracks=metric.active_tracks,
                    total_interval_count=metric.total_interval_count,
                    average_speed_kph=metric.average_speed_kph,
                    max_queue_length_m=metric.max_queue_length_m,
                    processing_latency_ms=metric.processing_latency_ms,
                    payload=metric.model_dump(mode="json"),
                )
            )

    async def save_alert(self, alert: Alert) -> None:
        async with self.database.session() as session:
            session.add(
                AlertRow(
                    alert_id=alert.alert_id,
                    camera_id=alert.camera_id,
                    observed_at=alert.observed_at,
                    alert_type=alert.alert_type.value,
                    severity=alert.severity.value,
                    status=alert.status.value,
                    title=alert.title,
                    description=alert.description,
                    payload=alert.model_dump(mode="json"),
                )
            )

    async def save_control(self, recommendation: ControlRecommendation) -> None:
        async with self.database.session() as session:
            session.add(
                ControlRecommendationRow(
                    recommendation_id=recommendation.recommendation_id,
                    camera_id=recommendation.camera_id,
                    observed_at=recommendation.observed_at,
                    intersection_id=recommendation.intersection_id,
                    recommended_phase_id=recommendation.recommended_phase_id,
                    payload=recommendation.model_dump(mode="json"),
                )
            )

    async def save_forecast(self, forecast: CongestionForecast) -> None:
        async with self.database.session() as session:
            session.add(
                ForecastRow(
                    forecast_id=forecast.forecast_id,
                    camera_id=forecast.camera_id,
                    observed_at=forecast.observed_at,
                    model_version=forecast.model_version,
                    payload=forecast.model_dump(mode="json"),
                )
            )

    async def save_drift(self, report: DriftReport) -> None:
        async with self.database.session() as session:
            session.add(
                DriftReportRow(
                    report_id=report.report_id,
                    camera_id=report.camera_id,
                    observed_at=report.observed_at,
                    degraded=report.degraded,
                    payload=report.model_dump(mode="json"),
                )
            )

    async def save_review_item(self, item: ReviewItem) -> None:
        async with self.database.session() as session:
            session.add(
                ReviewItemRow(
                    review_id=item.review_id,
                    camera_id=item.camera_id,
                    created_at=item.created_at,
                    status=item.status.value,
                    reason=item.reason,
                    image_path=item.image_path,
                    confidence=item.confidence,
                    payload=item.model_dump(mode="json"),
                )
            )

    async def save_audit(self, record: AuditRecord) -> None:
        async with self.database.session() as session:
            session.add(
                AuditLogRow(
                    audit_id=record.audit_id,
                    occurred_at=record.occurred_at,
                    actor=record.actor,
                    action=record.action,
                    resource_type=record.resource_type,
                    resource_id=record.resource_id,
                    payload=record.model_dump(mode="json"),
                )
            )

    async def list_cameras(self) -> list[dict[str, Any]]:
        async with self.database.session() as session:
            rows = (await session.execute(select(CameraRow).order_by(CameraRow.camera_id))).scalars()
            return [
                {
                    "camera_id": row.camera_id,
                    "name": row.name,
                    "source_uri": row.source_uri_redacted,
                    "latitude": row.latitude,
                    "longitude": row.longitude,
                    "status": row.status,
                    "last_seen_at": row.last_seen_at,
                    "config": row.config,
                }
                for row in rows
            ]

    async def latest_metric(self, camera_id: str | None = None) -> dict[str, Any] | None:
        statement = select(TrafficMetricRow).order_by(desc(TrafficMetricRow.observed_at)).limit(1)
        if camera_id:
            statement = statement.where(TrafficMetricRow.camera_id == camera_id)
        async with self.database.session() as session:
            row = (await session.execute(statement)).scalar_one_or_none()
            return row.payload if row else None

    async def metric_history(
        self,
        camera_id: str,
        minutes: int = 60,
        limit: int = 5_000,
    ) -> list[dict[str, Any]]:
        cutoff = datetime.now(UTC) - timedelta(minutes=minutes)
        statement = (
            select(TrafficMetricRow)
            .where(
                TrafficMetricRow.camera_id == camera_id,
                TrafficMetricRow.observed_at >= cutoff,
            )
            .order_by(TrafficMetricRow.observed_at)
            .limit(limit)
        )
        async with self.database.session() as session:
            rows = (await session.execute(statement)).scalars()
            return [row.payload for row in rows]

    async def list_alerts(
        self,
        camera_id: str | None = None,
        status: AlertStatus | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        statement = select(AlertRow).order_by(desc(AlertRow.observed_at)).limit(limit)
        if camera_id:
            statement = statement.where(AlertRow.camera_id == camera_id)
        if status:
            statement = statement.where(AlertRow.status == status.value)
        async with self.database.session() as session:
            rows = (await session.execute(statement)).scalars()
            return [row.payload for row in rows]

    async def update_alert_status(self, alert_id: str, status: AlertStatus) -> bool:
        async with self.database.session() as session:
            row = await session.get(AlertRow, alert_id)
            if row is None:
                return False
            row.status = status.value
            row.payload = {**row.payload, "status": status.value}
            return True

    async def latest_control(self, camera_id: str | None = None) -> dict[str, Any] | None:
        statement = (
            select(ControlRecommendationRow)
            .order_by(desc(ControlRecommendationRow.observed_at))
            .limit(1)
        )
        if camera_id:
            statement = statement.where(ControlRecommendationRow.camera_id == camera_id)
        async with self.database.session() as session:
            row = (await session.execute(statement)).scalar_one_or_none()
            return row.payload if row else None

    async def latest_forecast(self, camera_id: str | None = None) -> dict[str, Any] | None:
        statement = select(ForecastRow).order_by(desc(ForecastRow.observed_at)).limit(1)
        if camera_id:
            statement = statement.where(ForecastRow.camera_id == camera_id)
        async with self.database.session() as session:
            row = (await session.execute(statement)).scalar_one_or_none()
            return row.payload if row else None

    async def list_review_items(
        self,
        status: ReviewStatus | None = ReviewStatus.PENDING,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        statement = select(ReviewItemRow).order_by(desc(ReviewItemRow.created_at)).limit(limit)
        if status:
            statement = statement.where(ReviewItemRow.status == status.value)
        async with self.database.session() as session:
            rows = (await session.execute(statement)).scalars()
            return [row.payload for row in rows]

    async def update_review_status(self, review_id: str, status: ReviewStatus) -> bool:
        async with self.database.session() as session:
            row = await session.get(ReviewItemRow, review_id)
            if row is None:
                return False
            row.status = status.value
            row.payload = {**row.payload, "status": status.value}
            return True
