from __future__ import annotations

from pathlib import Path

import pytest

from urbanflow.domain.models import CameraConfig
from urbanflow.settings import Settings, load_camera_config


@pytest.fixture
def camera() -> CameraConfig:
    return load_camera_config(Path("configs/cameras/synthetic_intersection.yaml"))


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    resolved = Settings(
        database_url="memory://",
        artifact_dir=tmp_path / "artifacts",
        camera_config=Path("configs/cameras/synthetic_intersection.yaml"),
        event_bus="memory",
        json_logs=False,
    )
    resolved.ensure_directories()
    return resolved
