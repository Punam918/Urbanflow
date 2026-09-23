from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, ORJSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel

from urbanflow import __version__
from urbanflow.api.security import actor_name, require_api_key
from urbanflow.domain.models import (
    AlertStatus,
    AuditRecord,
    CameraConfig,
    ReviewItem,
    ReviewStatus,
)
from urbanflow.events.bus import EventBus, create_event_bus
from urbanflow.events.schemas import EventEnvelope, EventType
from urbanflow.observability.tracing import configure_tracing
from urbanflow.persistence.contracts import Repository
from urbanflow.persistence.factory import StorageRuntime, create_storage
from urbanflow.pipeline.runner import MultiCameraSupervisor, build_runner
from urbanflow.review.cvat import export_cvat_image_task
from urbanflow.settings import Settings, get_settings, load_camera_configs
from urbanflow.vision.reid import CrossCameraMatcher

logger = logging.getLogger(__name__)


class BroadcastManager:
    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections.add(websocket)

    async def disconnect(self, websocket: WebSocket) -> None:
        async with self._lock:
            self._connections.discard(websocket)

    async def broadcast(self, payload: dict[str, Any]) -> None:
        stale: list[WebSocket] = []
        async with self._lock:
            connections = list(self._connections)
        for connection in connections:
            try:
                await connection.send_json(payload)
            except Exception:
                stale.append(connection)
        for connection in stale:
            await self.disconnect(connection)


@dataclass(slots=True)
class RuntimeState:
    settings: Settings
    cameras: list[CameraConfig]
    storage: StorageRuntime
    repository: Repository
    event_bus: EventBus
    broadcaster: BroadcastManager
    latest_events: dict[str, dict[str, Any]] = field(default_factory=dict)
    relay_task: asyncio.Task[None] | None = None
    pipeline_task: asyncio.Task[None] | None = None
    supervisor: MultiCameraSupervisor | None = None


class StatusUpdate(BaseModel):
    status: str


class ReviewExportRequest(BaseModel):
    review_ids: list[str] | None = None
    status: ReviewStatus | None = ReviewStatus.PENDING


async def _relay_events(runtime: RuntimeState) -> None:
    async for event in runtime.event_bus.subscribe():
        key = f"{event.camera_id}:{event.event_type.value}"
        payload = event.model_dump(mode="json")
        runtime.latest_events[key] = payload
        await runtime.broadcaster.broadcast(payload)


def _load_cameras(settings: Settings, cameras: list[CameraConfig] | None) -> list[CameraConfig]:
    return cameras if cameras is not None else load_camera_configs(settings.camera_config)


def create_app(
    settings: Settings | None = None,
    cameras: list[CameraConfig] | None = None,
    *,
    start_demo: bool = False,
) -> FastAPI:
    resolved_settings = settings or get_settings()
    resolved_cameras = _load_cameras(resolved_settings, cameras)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        storage = await create_storage(resolved_settings.database_url)
        repository = storage.repository
        for camera in resolved_cameras:
            await repository.upsert_camera(camera)
        event_bus = create_event_bus(resolved_settings, group_suffix="api")
        await event_bus.start()
        runtime = RuntimeState(
            settings=resolved_settings,
            cameras=resolved_cameras,
            storage=storage,
            repository=repository,
            event_bus=event_bus,
            broadcaster=BroadcastManager(),
        )
        app.state.runtime = runtime
        runtime.relay_task = asyncio.create_task(_relay_events(runtime), name="event-relay")
        await asyncio.sleep(0)
        if start_demo:
            reid = CrossCameraMatcher() if resolved_settings.reid_enabled else None
            runners = [
                build_runner(
                    resolved_settings,
                    camera,
                    event_bus,
                    repository,
                    reid_matcher=reid,
                )
                for camera in resolved_cameras
            ]
            runtime.supervisor = MultiCameraSupervisor(runners)
            runtime.pipeline_task = asyncio.create_task(
                runtime.supervisor.run(),
                name="demo-pipelines",
            )
        try:
            yield
        finally:
            if runtime.pipeline_task is not None:
                runtime.pipeline_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await runtime.pipeline_task
            if runtime.supervisor is not None:
                await runtime.supervisor.close()
            if runtime.relay_task is not None:
                runtime.relay_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await runtime.relay_task
            await event_bus.close()
            await storage.close()

    app = FastAPI(
        title="UrbanFlow AI API",
        version=__version__,
        description="Traffic intelligence, alerts, forecasting, and advisory signal-control API.",
        default_response_class=ORJSONResponse,
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    configure_tracing(
        app,
        enabled=resolved_settings.otel_enabled,
        endpoint=resolved_settings.otel_endpoint,
    )

    @app.get("/")
    async def root() -> dict[str, Any]:
        return {
            "name": "UrbanFlow AI",
            "version": __version__,
            "docs": "/docs",
            "health": "/health/ready",
            "websocket": "/ws/live",
            "safety": "Signal outputs are advisory and simulation-only.",
        }

    @app.get("/health/live")
    async def liveness() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready")
    async def readiness(request: Request) -> dict[str, Any]:
        runtime: RuntimeState = request.app.state.runtime
        await runtime.storage.ping()
        return {
            "status": "ready",
            "database": runtime.storage.backend,
            "event_bus": runtime.settings.event_bus,
            "camera_count": len(runtime.cameras),
            "demo_pipeline": runtime.pipeline_task is not None,
        }

    @app.get("/metrics", include_in_schema=False)
    async def prometheus_metrics() -> Response:
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.get("/api/v1/cameras")
    async def list_cameras(request: Request) -> list[dict[str, Any]]:
        runtime: RuntimeState = request.app.state.runtime
        return await runtime.repository.list_cameras()

    @app.get("/api/v1/cameras/{camera_id}/snapshot")
    async def camera_snapshot(camera_id: str, request: Request) -> FileResponse:
        runtime: RuntimeState = request.app.state.runtime
        path = runtime.settings.artifact_dir / "snapshots" / f"{camera_id}.jpg"
        if not path.exists():
            raise HTTPException(status_code=404, detail="Snapshot not available yet")
        return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @app.get("/api/v1/metrics/latest")
    async def latest_metric(
        request: Request,
        camera_id: str | None = None,
    ) -> dict[str, Any]:
        runtime: RuntimeState = request.app.state.runtime
        metric = await runtime.repository.latest_metric(camera_id)
        if metric is None:
            raise HTTPException(status_code=404, detail="No metrics available")
        return metric

    @app.get("/api/v1/metrics/history")
    async def metric_history(
        request: Request,
        camera_id: str,
        minutes: int = Query(default=60, ge=1, le=10_080),
    ) -> list[dict[str, Any]]:
        runtime: RuntimeState = request.app.state.runtime
        return await runtime.repository.metric_history(camera_id, minutes=minutes)

    @app.get("/api/v1/alerts")
    async def list_alerts(
        request: Request,
        camera_id: str | None = None,
        status: AlertStatus | None = None,
        limit: int = Query(default=200, ge=1, le=2_000),
    ) -> list[dict[str, Any]]:
        runtime: RuntimeState = request.app.state.runtime
        return await runtime.repository.list_alerts(camera_id, status, limit)

    @app.patch("/api/v1/alerts/{alert_id}", dependencies=[Depends(require_api_key)])
    async def update_alert(
        alert_id: str,
        body: StatusUpdate,
        request: Request,
        actor: str = Depends(actor_name),
    ) -> dict[str, str]:
        runtime: RuntimeState = request.app.state.runtime
        try:
            alert_status = AlertStatus(body.status)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="Invalid alert status") from exc
        updated = await runtime.repository.update_alert_status(alert_id, alert_status)
        if not updated:
            raise HTTPException(status_code=404, detail="Alert not found")
        await runtime.repository.save_audit(
            AuditRecord(
                actor=actor,
                action="alert_status_updated",
                resource_type="alert",
                resource_id=alert_id,
                details={"status": alert_status.value},
            )
        )
        return {"alert_id": alert_id, "status": alert_status.value}

    @app.get("/api/v1/control/latest")
    async def latest_control(
        request: Request,
        camera_id: str | None = None,
    ) -> dict[str, Any]:
        runtime: RuntimeState = request.app.state.runtime
        recommendation = await runtime.repository.latest_control(camera_id)
        if recommendation is None:
            raise HTTPException(status_code=404, detail="No recommendation available")
        return recommendation

    @app.get("/api/v1/forecasts/latest")
    async def latest_forecast(
        request: Request,
        camera_id: str | None = None,
    ) -> dict[str, Any]:
        runtime: RuntimeState = request.app.state.runtime
        forecast = await runtime.repository.latest_forecast(camera_id)
        if forecast is None:
            raise HTTPException(status_code=404, detail="No forecast available")
        return forecast

    @app.get("/api/v1/review/items")
    async def review_items(
        request: Request,
        status: ReviewStatus | None = ReviewStatus.PENDING,
        limit: int = Query(default=200, ge=1, le=2_000),
    ) -> list[dict[str, Any]]:
        runtime: RuntimeState = request.app.state.runtime
        return await runtime.repository.list_review_items(status, limit)

    @app.patch("/api/v1/review/items/{review_id}", dependencies=[Depends(require_api_key)])
    async def update_review_item(
        review_id: str,
        body: StatusUpdate,
        request: Request,
        actor: str = Depends(actor_name),
    ) -> dict[str, str]:
        runtime: RuntimeState = request.app.state.runtime
        try:
            review_status = ReviewStatus(body.status)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="Invalid review status") from exc
        updated = await runtime.repository.update_review_status(review_id, review_status)
        if not updated:
            raise HTTPException(status_code=404, detail="Review item not found")
        await runtime.repository.save_audit(
            AuditRecord(
                actor=actor,
                action="review_status_updated",
                resource_type="review_item",
                resource_id=review_id,
                details={"status": review_status.value},
            )
        )
        return {"review_id": review_id, "status": review_status.value}

    @app.post("/api/v1/review/export", dependencies=[Depends(require_api_key)])
    async def export_review(
        body: ReviewExportRequest,
        request: Request,
        actor: str = Depends(actor_name),
    ) -> FileResponse:
        runtime: RuntimeState = request.app.state.runtime
        rows = await runtime.repository.list_review_items(body.status, limit=2_000)
        if body.review_ids is not None:
            selected = set(body.review_ids)
            rows = [row for row in rows if row.get("review_id") in selected]
        items = [ReviewItem.model_validate(row) for row in rows]
        if not items:
            raise HTTPException(status_code=404, detail="No review items to export")
        filename = f"cvat_review_{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}.zip"
        path = runtime.settings.artifact_dir / "review" / filename
        await asyncio.to_thread(export_cvat_image_task, items, path)
        await runtime.repository.save_audit(
            AuditRecord(
                actor=actor,
                action="cvat_export_created",
                resource_type="review_export",
                resource_id=filename,
                details={"item_count": len(items)},
            )
        )
        return FileResponse(path, media_type="application/zip", filename=filename)

    @app.websocket("/ws/live")
    async def live_feed(websocket: WebSocket) -> None:
        runtime: RuntimeState = websocket.app.state.runtime
        await runtime.broadcaster.connect(websocket)
        try:
            await websocket.send_json(
                {
                    "event_type": "snapshot",
                    "occurred_at": datetime.now(UTC).isoformat(),
                    "payload": list(runtime.latest_events.values()),
                }
            )
            while True:
                await websocket.receive_text()
        except WebSocketDisconnect:
            pass
        finally:
            await runtime.broadcaster.disconnect(websocket)

    return app
