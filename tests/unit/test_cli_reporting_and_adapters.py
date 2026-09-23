from __future__ import annotations

import csv
import json
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest
from typer.testing import CliRunner

from urbanflow.cli import app
from urbanflow.domain.frame import FramePacket
from urbanflow.domain.models import DetectorConfig
from urbanflow.edge.deepstream_bridge import DeepStreamMessageError, parse_deepstream_message
from urbanflow.evaluation.operational import (
    binary_classification_metrics,
    mean_absolute_error,
    root_mean_squared_error,
)
from urbanflow.evaluation.report import build_markdown_report
from urbanflow.logging import JsonFormatter, configure_logging
from urbanflow.vision.detector import SyntheticTruthDetector, create_detector


runner = CliRunner()


def _write_training_csv(path: Path, rows: int = 100) -> None:
    start = datetime(2026, 1, 1, tzinfo=UTC)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["timestamp", "queue_length_m"])
        writer.writeheader()
        for index in range(rows):
            writer.writerow(
                {
                    "timestamp": (start + timedelta(minutes=index)).isoformat(),
                    "queue_length_m": float(index % 17),
                }
            )


def test_cli_calibration_forecast_and_simulation(tmp_path: Path) -> None:
    correspondences = tmp_path / "points.csv"
    correspondences.write_text(
        "image_x,image_y,world_x,world_y\n"
        "0,0,0,0\n10,0,10,0\n10,10,10,10\n0,10,0,10\n5,5,5,5\n",
        encoding="utf-8",
    )
    calibration = tmp_path / "calibration.yaml"
    result = runner.invoke(
        app,
        ["calibrate", "--correspondences", str(correspondences), "--output", str(calibration)],
    )
    assert result.exit_code == 0, result.output
    assert calibration.exists()

    training = tmp_path / "training.csv"
    _write_training_csv(training)
    model = tmp_path / "forecast.json"
    result = runner.invoke(
        app,
        [
            "train-forecast",
            "--input-csv",
            str(training),
            "--output",
            str(model),
            "--lags",
            "6",
        ],
    )
    assert result.exit_code == 0, result.output
    assert model.exists()
    assert model.with_suffix(".evaluation.json").exists()

    report = tmp_path / "control.json"
    result = runner.invoke(
        app,
        ["simulate-control", "--seeds", "2", "--duration-s", "60", "--output", str(report)],
    )
    assert result.exit_code == 0, result.output
    assert len(json.loads(report.read_text(encoding="utf-8"))["runs"]) == 4


def test_markdown_report_and_logging(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = build_markdown_report(
        "Benchmark",
        {"hardware": "cpu", "seed": 7},
        {"Latency": {"p95_ms": 12.3456, "domains": {"day": 10.0}}},
        tmp_path / "report.md",
    )
    text = path.read_text(encoding="utf-8")
    assert "# Benchmark" in text
    assert "12.3456" in text
    assert "real-time" in text

    formatter = JsonFormatter()
    record = logging.LogRecord("test", logging.INFO, __file__, 1, "hello", (), None)
    record.camera_id = "camera-1"
    payload = json.loads(formatter.format(record))
    assert payload["camera_id"] == "camera-1"
    assert payload["message"] == "hello"

    configure_logging("INFO", json_logs=False)
    logging.getLogger("urbanflow-test").info("configured")
    assert "configured" in capsys.readouterr().out


@pytest.mark.asyncio
async def test_synthetic_detector_and_factory_validation() -> None:
    config = DetectorConfig(
        backend="synthetic",
        synthetic_miss_rate=0.0,
        synthetic_position_noise_px=0.0,
    )
    detector = SyntheticTruthDetector(config)
    image = np.zeros((40, 50, 3), dtype=np.uint8)
    frame = FramePacket(
        "camera",
        1,
        datetime.now(UTC),
        image,
        metadata={
            "truth_detections": [
                {
                    "bbox": {"x1": 1, "y1": 2, "x2": 20, "y2": 30},
                    "label": "car",
                    "class_id": 2,
                    "confidence": 0.95,
                    "truth_id": 7,
                }
            ]
        },
    )
    detections = await detector.detect(frame)
    assert detections[0].attributes["truth_id"] == 7
    assert create_detector(config).__class__ is SyntheticTruthDetector
    with pytest.raises(ValueError, match="Unknown detector"):
        create_detector(config.model_copy(update={"backend": "unsupported"}))


def test_deepstream_bridge_all_envelope_forms() -> None:
    camera_id, timestamp, detections = parse_deepstream_message(
        json.dumps(
            {
                "camera_id": "camera-1",
                "timestamp": "2026-01-01T00:00:00",
                "objects": [
                    {
                        "rect": {"left": 1, "top": 2, "width": 3, "height": 4},
                        "class": "bus",
                        "attributes": {"lane": "north"},
                    }
                ],
            }
        ).encode()
    )
    assert camera_id == "camera-1"
    assert timestamp.tzinfo is not None
    assert detections[0].bbox.x2 == 4
    assert detections[0].attributes["lane"] == "north"

    with pytest.raises(DeepStreamMessageError, match="valid JSON"):
        parse_deepstream_message("{")
    with pytest.raises(DeepStreamMessageError, match="objects must be a list"):
        parse_deepstream_message({"camera_id": "camera", "objects": {}})
    with pytest.raises(DeepStreamMessageError, match="must be an object"):
        parse_deepstream_message({"camera_id": "camera", "objects": [1]})
    with pytest.raises(DeepStreamMessageError, match="supported bbox"):
        parse_deepstream_message({"camera_id": "camera", "objects": [{}]})


def test_operational_metric_errors_and_zero_division_paths() -> None:
    assert root_mean_squared_error([0, 2], [0, 0]) == pytest.approx(np.sqrt(2))
    metrics = binary_classification_metrics([False, False], [False, False])
    assert metrics["precision"] == 0.0
    assert metrics["recall"] == 0.0
    with pytest.raises(ValueError):
        mean_absolute_error([], [])
    with pytest.raises(ValueError):
        binary_classification_metrics([True], [])


def test_cli_mlflow_command_parses_tags(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    report = tmp_path / "report.json"
    report.write_text('{"latency": 3.0}', encoding="utf-8")
    config = tmp_path / "config.yaml"
    config.write_text("seed: 7\n", encoding="utf-8")
    captured: dict[str, object] = {}

    def fake_log(report_path: Path, **kwargs: object) -> str:
        captured["report"] = report_path
        captured.update(kwargs)
        return "run-cli-123"

    monkeypatch.setattr("urbanflow.cli.log_report_to_mlflow", fake_log)
    result = runner.invoke(
        app,
        [
            "log-mlflow",
            "--report",
            str(report),
            "--config",
            str(config),
            "--experiment",
            "urbanflow-test",
            "--tag",
            "profile=synthetic",
        ],
    )

    assert result.exit_code == 0, result.output
    assert "run-cli-123" in result.output
    assert captured["experiment_name"] == "urbanflow-test"
    assert captured["tags"] == {"profile": "synthetic"}


def test_cli_mlflow_command_rejects_invalid_tag(tmp_path: Path) -> None:
    report = tmp_path / "report.json"
    report.write_text("{}", encoding="utf-8")
    result = runner.invoke(app, ["log-mlflow", "--report", str(report), "--tag", "invalid"])

    assert result.exit_code != 0
    assert "KEY=VALUE" in result.output
