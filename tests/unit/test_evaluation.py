from __future__ import annotations

import pytest

from urbanflow.evaluation.latency import LatencyRecorder
from urbanflow.evaluation.operational import (
    binary_classification_metrics,
    lane_count_error,
    mean_absolute_error,
)


def test_operational_metrics() -> None:
    assert mean_absolute_error([1, 2, 3], [2, 2, 1]) == pytest.approx(1.0)
    classification = binary_classification_metrics([True, False, True], [True, True, False])
    assert classification["precision"] == pytest.approx(0.5)
    counts = lane_count_error(
        [{"north": 10, "east": 4}],
        [{"north": 8, "east": 5}],
    )
    assert counts["north"]["mae"] == pytest.approx(2.0)
    assert counts["east"]["bias"] == pytest.approx(1.0)


def test_latency_summary() -> None:
    recorder = LatencyRecorder([10, 20, 30, 40])
    summary = recorder.summary()
    assert summary["count"] == 4
    assert summary["p50_ms"] == pytest.approx(25.0)
    assert summary["p95_ms"] > 30
