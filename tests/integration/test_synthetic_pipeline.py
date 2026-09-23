from __future__ import annotations

import pytest

from urbanflow.events.bus import MemoryEventBus
from urbanflow.persistence.memory import MemoryRepository
from urbanflow.pipeline.runner import build_runner
from urbanflow.settings import Settings, load_camera_config


@pytest.mark.integration
@pytest.mark.asyncio
async def test_synthetic_pipeline_persists_metric_and_snapshot(
    settings: Settings,
) -> None:
    camera = load_camera_config(settings.camera_config)
    repository = MemoryRepository()
    bus = MemoryEventBus()
    await bus.start()
    runner = build_runner(
        settings,
        camera,
        bus,
        repository,
        realtime=False,
    )
    try:
        await runner.run(max_frames=45)
        metric = await repository.latest_metric(camera.id)
        cameras = await repository.list_cameras()
        assert metric is not None
        assert metric["camera_id"] == camera.id
        assert metric["processing_latency_ms"] >= 0
        assert cameras[0]["status"] == "online"
        assert (settings.artifact_dir / "snapshots" / f"{camera.id}.jpg").exists()
        assert runner.latency_recorder.summary()["count"] == 45
    finally:
        await bus.close()
