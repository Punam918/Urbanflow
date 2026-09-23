from __future__ import annotations

from collections import defaultdict
from typing import Iterable

import numpy as np


def mean_absolute_error(actual: Iterable[float], predicted: Iterable[float]) -> float:
    actual_array = np.asarray(list(actual), dtype=float)
    predicted_array = np.asarray(list(predicted), dtype=float)
    if actual_array.shape != predicted_array.shape or actual_array.size == 0:
        raise ValueError("actual and predicted must have the same non-empty shape")
    return float(np.mean(np.abs(actual_array - predicted_array)))


def root_mean_squared_error(actual: Iterable[float], predicted: Iterable[float]) -> float:
    actual_array = np.asarray(list(actual), dtype=float)
    predicted_array = np.asarray(list(predicted), dtype=float)
    if actual_array.shape != predicted_array.shape or actual_array.size == 0:
        raise ValueError("actual and predicted must have the same non-empty shape")
    return float(np.sqrt(np.mean((actual_array - predicted_array) ** 2)))


def binary_classification_metrics(
    true_labels: Iterable[bool],
    predicted_labels: Iterable[bool],
) -> dict[str, float | int]:
    truth = list(true_labels)
    predictions = list(predicted_labels)
    if len(truth) != len(predictions) or not truth:
        raise ValueError("label sequences must have equal non-zero length")
    tp = sum(expected and predicted for expected, predicted in zip(truth, predictions, strict=True))
    fp = sum(not expected and predicted for expected, predicted in zip(truth, predictions, strict=True))
    fn = sum(expected and not predicted for expected, predicted in zip(truth, predictions, strict=True))
    tn = sum(not expected and not predicted for expected, predicted in zip(truth, predictions, strict=True))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2.0 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "true_positive": tp,
        "false_positive": fp,
        "false_negative": fn,
        "true_negative": tn,
        "precision": precision,
        "recall": recall,
        "f1": f1,
    }


def lane_count_error(
    actual: list[dict[str, float]],
    predicted: list[dict[str, float]],
) -> dict[str, dict[str, float]]:
    if len(actual) != len(predicted):
        raise ValueError("actual and predicted intervals must have equal length")
    errors: dict[str, list[float]] = defaultdict(list)
    absolute_actual: dict[str, list[float]] = defaultdict(list)
    for actual_row, predicted_row in zip(actual, predicted, strict=True):
        lanes = set(actual_row) | set(predicted_row)
        for lane in lanes:
            actual_value = float(actual_row.get(lane, 0.0))
            predicted_value = float(predicted_row.get(lane, 0.0))
            errors[lane].append(predicted_value - actual_value)
            absolute_actual[lane].append(actual_value)
    return {
        lane: {
            "mae": float(np.mean(np.abs(values))),
            "bias": float(np.mean(values)),
            "mape": float(
                np.mean(
                    [
                        abs(error) / max(abs(actual_value), 1.0)
                        for error, actual_value in zip(
                            values,
                            absolute_actual[lane],
                            strict=True,
                        )
                    ]
                )
            ),
        }
        for lane, values in errors.items()
    }
