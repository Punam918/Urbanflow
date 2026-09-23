from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any


def evaluate_motmetrics(
    ground_truth_file: str | Path,
    prediction_file: str | Path,
) -> dict[str, Any]:
    try:
        import motmetrics as mm
    except ImportError as exc:
        raise RuntimeError("Install evaluation extras: `uv sync --extra evaluation`") from exc
    ground_truth = mm.io.loadtxt(str(ground_truth_file), fmt="motchallenge", min_confidence=1)
    predictions = mm.io.loadtxt(str(prediction_file), fmt="motchallenge")
    accumulator = mm.utils.compare_to_groundtruth(ground_truth, predictions, "iou", distth=0.5)
    metrics = mm.metrics.create()
    summary = metrics.compute(
        accumulator,
        metrics=["mota", "idf1", "precision", "recall", "num_switches", "num_fragmentations"],
        name="sequence",
    )
    return {key: float(value) for key, value in summary.loc["sequence"].to_dict().items()}


def run_trackeval(
    benchmark: str,
    split: str,
    tracker_folder: str | Path,
    output_json: str | Path,
    trackeval_root: str | Path | None = None,
) -> dict[str, Any]:
    root = Path(trackeval_root or os.environ.get("TRACKEVAL_ROOT", ""))
    script = root / "scripts" / "run_mot_challenge.py"
    if not script.exists():
        raise RuntimeError(
            "TrackEval not found. Clone TrackEval separately, set TRACKEVAL_ROOT, and follow "
            "docs/EVALUATION_PROTOCOL.md. UrbanFlow does not vendor that project."
        )
    command = [
        sys.executable,
        str(script),
        "--BENCHMARK",
        benchmark,
        "--SPLIT_TO_EVAL",
        split,
        "--TRACKERS_FOLDER",
        str(tracker_folder),
        "--METRICS",
        "HOTA",
        "CLEAR",
        "Identity",
        "--USE_PARALLEL",
        "False",
    ]
    completed = subprocess.run(command, check=True, text=True, capture_output=True)
    payload = {"command": command, "stdout": completed.stdout, "stderr": completed.stderr}
    Path(output_json).write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload
