from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from uuid import uuid4

import orjson
from pydantic import BaseModel, Field


class EventType(StrEnum):
    TRACKS = "tracks"
    TRAFFIC_METRIC = "traffic_metric"
    ALERT = "alert"
    CONTROL_RECOMMENDATION = "control_recommendation"
    CONGESTION_FORECAST = "congestion_forecast"
    DRIFT_REPORT = "drift_report"
    REVIEW_ITEM = "review_item"
    CAMERA_STATUS = "camera_status"


TOPICS: dict[EventType, str] = {
    EventType.TRACKS: "urbanflow.tracks.v1",
    EventType.TRAFFIC_METRIC: "urbanflow.traffic-metrics.v1",
    EventType.ALERT: "urbanflow.alerts.v1",
    EventType.CONTROL_RECOMMENDATION: "urbanflow.control-recommendations.v1",
    EventType.CONGESTION_FORECAST: "urbanflow.congestion-forecasts.v1",
    EventType.DRIFT_REPORT: "urbanflow.drift-reports.v1",
    EventType.REVIEW_ITEM: "urbanflow.review-items.v1",
    EventType.CAMERA_STATUS: "urbanflow.camera-status.v1",
}


class EventEnvelope(BaseModel):
    schema_version: str = "1.0"
    event_id: str = Field(default_factory=lambda: str(uuid4()))
    event_type: EventType
    camera_id: str
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    payload: dict[str, Any]
    trace_id: str | None = None

    def to_bytes(self) -> bytes:
        return orjson.dumps(self.model_dump(mode="json"))

    @classmethod
    def from_bytes(cls, raw: bytes) -> EventEnvelope:
        return cls.model_validate(orjson.loads(raw))


def envelope_for(
    event_type: EventType,
    camera_id: str,
    payload: BaseModel | dict[str, Any],
) -> EventEnvelope:
    data = payload.model_dump(mode="json") if isinstance(payload, BaseModel) else payload
    return EventEnvelope(event_type=event_type, camera_id=camera_id, payload=data)
