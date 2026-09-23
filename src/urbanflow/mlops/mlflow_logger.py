"""Small, explicit MLflow adapter for versioned UrbanFlow experiment reports."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

_METRIC_KEY_PATTERN = re.compile(r"[^A-Za-z0-9_./ -]+")


def _metric_key(parts: Sequence[str]) -> str:
    raw = ".".join(part for part in parts if part)
    cleaned = _METRIC_KEY_PATTERN.sub("_", raw).strip(". ")
    return cleaned[:250]


def extract_numeric_metrics(
    payload: Mapping[str, Any],
    *,
    prefix: str | None = None,
    max_metrics: int = 500,
) -> dict[str, float]:
    """Flatten finite numeric dictionary leaves into MLflow-safe metric names.

    Lists are skipped deliberately. Experiment reports often contain per-frame or
    per-seed arrays, and logging every element would make the tracking server noisy.
    Aggregate those arrays in the report first, then log their dictionary summary.
    """

    metrics: dict[str, float] = {}
    initial_parts = [prefix] if prefix else []

    def visit(value: Any, parts: list[str]) -> None:
        if len(metrics) >= max_metrics:
            return
        if isinstance(value, Mapping):
            for key in sorted(value, key=str):
                visit(value[key], [*parts, str(key)])
            return
        if isinstance(value, bool) or isinstance(value, (list, tuple)):
            return
        if isinstance(value, (int, float)):
            numeric = float(value)
            key = _metric_key(parts)
            if key and math.isfinite(numeric):
                metrics[key] = numeric

    visit(payload, initial_parts)
    return metrics


def log_report_to_mlflow(
    report_path: str | Path,
    *,
    experiment_name: str,
    run_name: str | None = None,
    tracking_uri: str | None = None,
    config_paths: Sequence[str | Path] = (),
    tags: Mapping[str, str] | None = None,
) -> str:
    """Log a JSON report and related configs, returning the MLflow run ID.

    MLflow is imported lazily so the default UrbanFlow runtime stays lightweight.
    Install the `mlops` extra before calling this function.
    """

    try:
        import mlflow
    except ImportError as exc:  # pragma: no cover - exercised in environments without the optional extra
        raise RuntimeError("MLflow is not installed; install UrbanFlow with the 'mlops' extra") from exc

    report = Path(report_path).resolve()
    if not report.is_file():
        raise FileNotFoundError(report)
    payload = json.loads(report.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("MLflow report must contain a JSON object at the top level")

    configs = [Path(path).resolve() for path in config_paths]
    missing = [str(path) for path in configs if not path.is_file()]
    if missing:
        raise FileNotFoundError(f"Configuration artifact(s) not found: {', '.join(missing)}")

    digest = hashlib.sha256(report.read_bytes()).hexdigest()
    metrics = extract_numeric_metrics(payload)

    if tracking_uri:
        mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(experiment_name)

    with mlflow.start_run(run_name=run_name, tags=dict(tags or {})) as run:
        mlflow.log_params(
            {
                "report_file": report.name,
                "report_sha256": digest,
                "numeric_metric_count": len(metrics),
            }
        )
        if metrics:
            mlflow.log_metrics(metrics)
        mlflow.log_artifact(str(report), artifact_path="reports")
        for config in configs:
            mlflow.log_artifact(str(config), artifact_path="configs")
        return str(run.info.run_id)
