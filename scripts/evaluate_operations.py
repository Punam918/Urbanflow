#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from urbanflow.evaluation.operational import (
    binary_classification_metrics,
    lane_count_error,
    mean_absolute_error,
    root_mean_squared_error,
)


def column(rows: list[dict[str, str]], name: str) -> list[float]:
    if not rows or name not in rows[0]:
        raise ValueError(f"missing required column: {name}")
    return [float(row[name]) for row in rows]


def paired_metrics(
    rows: list[dict[str, str]],
    actual_column: str,
    predicted_column: str,
    unit_suffix: str,
) -> dict[str, float]:
    actual = column(rows, actual_column)
    predicted = column(rows, predicted_column)
    return {
        f"mae_{unit_suffix}": mean_absolute_error(actual, predicted),
        f"rmse_{unit_suffix}": root_mean_squared_error(actual, predicted),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("artifacts/reports/operational_metrics.json"))
    parser.add_argument(
        "--task",
        choices=["all", "speed", "queue", "counts", "incidents"],
        default="all",
    )
    args = parser.parse_args()
    with args.input.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise SystemExit("input CSV is empty")

    report: dict[str, object] = {"rows": len(rows), "task": args.task}
    available = set(rows[0])
    if args.task in {"all", "speed"} and {"speed_actual", "speed_predicted"} <= available:
        report["speed"] = paired_metrics(
            rows,
            "speed_actual",
            "speed_predicted",
            "kph",
        )
    if args.task in {"all", "queue"} and {"queue_actual", "queue_predicted"} <= available:
        report["queue"] = paired_metrics(
            rows,
            "queue_actual",
            "queue_predicted",
            "m",
        )
    if args.task in {"all", "incidents"} and {"incident_actual", "incident_predicted"} <= available:
        report["incident"] = binary_classification_metrics(
            [row["incident_actual"].lower() in {"1", "true", "yes"} for row in rows],
            [row["incident_predicted"].lower() in {"1", "true", "yes"} for row in rows],
        )
    if args.task in {"all", "counts"}:
        actual_columns = sorted(column_name for column_name in available if column_name.startswith("count_actual_"))
        if actual_columns:
            actual_rows: list[dict[str, float]] = []
            predicted_rows: list[dict[str, float]] = []
            for row in rows:
                actual_row: dict[str, float] = {}
                predicted_row: dict[str, float] = {}
                for actual_name in actual_columns:
                    lane_id = actual_name.removeprefix("count_actual_")
                    predicted_name = f"count_predicted_{lane_id}"
                    if predicted_name not in row:
                        raise ValueError(f"missing required column: {predicted_name}")
                    actual_row[lane_id] = float(row[actual_name])
                    predicted_row[lane_id] = float(row[predicted_name])
                actual_rows.append(actual_row)
                predicted_rows.append(predicted_row)
            report["counts"] = lane_count_error(actual_rows, predicted_rows)

    expected_key = {"speed": "speed", "queue": "queue", "counts": "counts", "incidents": "incident"}.get(args.task)
    if expected_key is not None and expected_key not in report:
        raise SystemExit(f"columns required for task {args.task!r} were not found")

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
