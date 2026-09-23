from __future__ import annotations

import json
import sys
import types
from pathlib import Path

import pytest

from urbanflow.mlops.mlflow_logger import extract_numeric_metrics, log_report_to_mlflow


def test_extract_numeric_metrics_skips_arrays_booleans_and_non_finite_values() -> None:
    payload = {
        "latency": {"p95-ms": 3.2, "samples": [1.0, 2.0]},
        "passed": True,
        "fps": 42,
        "invalid": float("nan"),
        "label": "synthetic",
    }

    assert extract_numeric_metrics(payload, prefix="cpu") == {
        "cpu.fps": 42.0,
        "cpu.latency.p95-ms": 3.2,
    }


def test_log_report_to_mlflow_uses_lazy_adapter(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    report = tmp_path / "report.json"
    report.write_text(json.dumps({"throughput": 12.5, "latency": {"p95": 8.0}}), encoding="utf-8")
    config = tmp_path / "config.yaml"
    config.write_text("seed: 7\n", encoding="utf-8")
    calls: list[tuple[str, object]] = []

    module = types.ModuleType("mlflow")

    class Run:
        info = types.SimpleNamespace(run_id="run-123")

        def __enter__(self) -> Run:
            calls.append(("enter", None))
            return self

        def __exit__(self, *_args: object) -> None:
            calls.append(("exit", None))

    module.set_tracking_uri = lambda uri: calls.append(("tracking_uri", uri))
    module.set_experiment = lambda name: calls.append(("experiment", name))
    module.start_run = lambda **kwargs: (calls.append(("start_run", kwargs)) or Run())
    module.log_params = lambda values: calls.append(("params", values))
    module.log_metrics = lambda values: calls.append(("metrics", values))
    module.log_artifact = lambda path, artifact_path=None: calls.append(("artifact", (path, artifact_path)))
    monkeypatch.setitem(sys.modules, "mlflow", module)

    run_id = log_report_to_mlflow(
        report,
        experiment_name="urbanflow-test",
        run_name="cpu-gate",
        tracking_uri="file:///tmp/mlruns",
        config_paths=[config],
        tags={"profile": "synthetic"},
    )

    assert run_id == "run-123"
    assert ("experiment", "urbanflow-test") in calls
    assert ("metrics", {"latency.p95": 8.0, "throughput": 12.5}) in calls
    assert any(name == "params" and value["report_sha256"] for name, value in calls)
    assert sum(1 for name, _value in calls if name == "artifact") == 2


def test_log_report_to_mlflow_rejects_non_object_report(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    report = tmp_path / "report.json"
    report.write_text("[]", encoding="utf-8")
    monkeypatch.setitem(sys.modules, "mlflow", types.ModuleType("mlflow"))

    with pytest.raises(ValueError, match="JSON object"):
        log_report_to_mlflow(report, experiment_name="urbanflow-test")
