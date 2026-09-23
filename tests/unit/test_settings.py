from __future__ import annotations

from pathlib import Path

import pytest

from urbanflow.settings import load_camera_configs


def test_rtsp_environment_expansion(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RTSP_URI", "rtsp://operator:secret.local:554/stream")
    camera = load_camera_configs(Path("configs/cameras/rtsp_camera.example.yaml"))[0]
    assert camera.source_uri == "rtsp://operator:secret.local:554/stream"
    assert camera.detector.backend == "ultralytics"


def test_missing_rtsp_environment_variable(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    variable = "URBANFLOW_TEST_MISSING_RTSP_URI"
    monkeypatch.delenv(variable, raising=False)
    monkeypatch.chdir(tmp_path)
    config = tmp_path / "camera.yaml"
    config.write_text(f"source_uri: ${{{variable}}}\n", encoding="utf-8")
    with pytest.raises(ValueError, match=variable):
        load_camera_configs(config)


def test_load_single_and_fleet_config() -> None:
    single = load_camera_configs(Path("configs/cameras/synthetic_intersection.yaml"))
    fleet = load_camera_configs(Path("configs/cameras/synthetic_fleet.yaml"))
    assert len(single) == 1
    assert len(fleet) == 2
    assert single[0].privacy.store_raw_frames is False
    assert all(camera.source_uri.startswith("synthetic://") for camera in fleet)
