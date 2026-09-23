from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from dotenv import load_dotenv
from pydantic import TypeAdapter
from pydantic_settings import BaseSettings, SettingsConfigDict

from urbanflow.domain.models import CameraConfig, CameraFleetConfig


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="URBANFLOW_",
        env_nested_delimiter="__",
        extra="ignore",
    )

    environment: str = "local"
    log_level: str = "INFO"
    json_logs: bool = True
    database_url: str = "memory://"
    event_bus: Literal["memory", "kafka"] = "memory"
    kafka_bootstrap_servers: str = "localhost:19092"
    kafka_group_id: str = "urbanflow-api"
    artifact_dir: Path = Path("artifacts")
    camera_config: Path = Path("configs/cameras/synthetic_intersection.yaml")
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]
    api_key: str | None = None
    metrics_interval_s: float = 1.0
    snapshot_interval_s: float = 1.0
    review_confidence_threshold: float = 0.45
    anpr_enabled: bool = False
    anpr_backend: Literal["disabled", "tesseract"] = "disabled"
    anpr_hmac_key: str = "development-only-change-me"
    reid_enabled: bool = False
    otel_enabled: bool = False
    otel_endpoint: str = "http://localhost:4317"
    kafka_auto_offset_reset: Literal["earliest", "latest"] = "latest"

    def ensure_directories(self) -> None:
        self.artifact_dir.mkdir(parents=True, exist_ok=True)
        (self.artifact_dir / "snapshots").mkdir(parents=True, exist_ok=True)
        (self.artifact_dir / "review").mkdir(parents=True, exist_ok=True)
        (self.artifact_dir / "reports").mkdir(parents=True, exist_ok=True)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_directories()
    return settings


def load_camera_configs(path: str | Path) -> list[CameraConfig]:
    config_path = Path(path)
    load_dotenv(override=False)
    source = config_path.read_text(encoding="utf-8")
    variables = sorted(set(re.findall(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}", source)))
    missing = [name for name in variables if name not in os.environ]
    if missing:
        names = ", ".join(missing)
        raise ValueError(f"camera configuration requires environment variable(s): {names}")
    raw = yaml.safe_load(os.path.expandvars(source))
    if isinstance(raw, dict) and "cameras" in raw:
        return TypeAdapter(CameraFleetConfig).validate_python(raw).cameras
    return [TypeAdapter(CameraConfig).validate_python(raw)]


def load_camera_config(path: str | Path) -> CameraConfig:
    cameras = load_camera_configs(path)
    if not cameras:
        raise ValueError("camera configuration contains no cameras")
    return cameras[0]
