from __future__ import annotations

import csv
import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np


@dataclass(slots=True)
class RidgeAutoregressiveModel:
    interval_s: float
    lags: int
    horizons_minutes: list[int]
    target_name: str
    feature_mean: list[float]
    feature_scale: list[float]
    coefficients: list[list[float]]
    intercepts: list[float]
    model_version: str = "ridge-ar-v1"

    def predict(self, recent_values: list[float], observed_at: datetime) -> dict[int, float]:
        if len(recent_values) < self.lags:
            raise ValueError(f"at least {self.lags} recent values are required")
        feature = _feature_vector(recent_values[-self.lags :], observed_at)
        mean = np.asarray(self.feature_mean, dtype=float)
        scale = np.asarray(self.feature_scale, dtype=float)
        normalized = (feature - mean) / scale
        coef = np.asarray(self.coefficients, dtype=float)
        intercept = np.asarray(self.intercepts, dtype=float)
        predictions = coef @ normalized + intercept
        return {
            horizon: max(0.0, float(value))
            for horizon, value in zip(self.horizons_minutes, predictions, strict=True)
        }

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> RidgeAutoregressiveModel:
        return cls(**json.loads(Path(path).read_text(encoding="utf-8")))


def _feature_vector(values: list[float], observed_at: datetime) -> np.ndarray:
    seconds = observed_at.hour * 3600 + observed_at.minute * 60 + observed_at.second
    angle = 2.0 * np.pi * seconds / 86_400.0
    return np.asarray([*values, np.sin(angle), np.cos(angle)], dtype=float)


def fit_ridge_autoregressive(
    timestamps: list[datetime],
    values: list[float],
    interval_s: float,
    target_name: str,
    lags: int = 12,
    horizons_minutes: list[int] | None = None,
    ridge_alpha: float = 1.0,
) -> RidgeAutoregressiveModel:
    horizons = horizons_minutes or [5, 10, 15]
    steps = [max(1, int(round(minutes * 60.0 / interval_s))) for minutes in horizons]
    max_step = max(steps)
    if len(values) <= lags + max_step:
        raise ValueError("not enough observations for requested lags and horizons")
    rows: list[np.ndarray] = []
    targets: list[list[float]] = []
    for index in range(lags, len(values) - max_step):
        rows.append(_feature_vector(values[index - lags : index], timestamps[index]))
        targets.append([values[index + step] for step in steps])
    x = np.vstack(rows)
    y = np.asarray(targets, dtype=float)
    feature_mean = x.mean(axis=0)
    feature_scale = x.std(axis=0)
    feature_scale[feature_scale < 1e-8] = 1.0
    x_norm = (x - feature_mean) / feature_scale
    x_augmented = np.column_stack([np.ones(len(x_norm)), x_norm])
    regularizer = np.eye(x_augmented.shape[1]) * ridge_alpha
    regularizer[0, 0] = 0.0
    weights = np.linalg.solve(x_augmented.T @ x_augmented + regularizer, x_augmented.T @ y)
    return RidgeAutoregressiveModel(
        interval_s=interval_s,
        lags=lags,
        horizons_minutes=horizons,
        target_name=target_name,
        feature_mean=feature_mean.tolist(),
        feature_scale=feature_scale.tolist(),
        coefficients=weights[1:, :].T.tolist(),
        intercepts=weights[0, :].tolist(),
    )


def evaluate_holdout(
    model: RidgeAutoregressiveModel,
    timestamps: list[datetime],
    values: list[float],
) -> dict[str, Any]:
    steps = [max(1, int(round(minutes * 60.0 / model.interval_s))) for minutes in model.horizons_minutes]
    start = max(model.lags, int(len(values) * 0.8))
    errors: dict[int, list[float]] = {horizon: [] for horizon in model.horizons_minutes}
    for index in range(start, len(values) - max(steps)):
        predictions = model.predict(values[index - model.lags : index], timestamps[index])
        for horizon, step in zip(model.horizons_minutes, steps, strict=True):
            errors[horizon].append(abs(predictions[horizon] - values[index + step]))
    return {
        "target": model.target_name,
        "holdout_start_index": start,
        "mae_by_horizon": {
            str(horizon): float(np.mean(items)) if items else None
            for horizon, items in errors.items()
        },
        "samples_by_horizon": {str(horizon): len(items) for horizon, items in errors.items()},
    }


def train_from_csv(
    input_csv: str | Path,
    output_model: str | Path,
    target_column: str,
    timestamp_column: str = "timestamp",
    interval_s: float = 60.0,
    lags: int = 12,
) -> dict[str, Any]:
    timestamps: list[datetime] = []
    values: list[float] = []
    with Path(input_csv).open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            timestamp = datetime.fromisoformat(row[timestamp_column].replace("Z", "+00:00"))
            if timestamp.tzinfo is None:
                timestamp = timestamp.replace(tzinfo=UTC)
            timestamps.append(timestamp)
            values.append(float(row[target_column]))
    split = max(lags + 20, int(len(values) * 0.8))
    model = fit_ridge_autoregressive(
        timestamps=timestamps[:split],
        values=values[:split],
        interval_s=interval_s,
        target_name=target_column,
        lags=lags,
    )
    model.save(output_model)
    evaluation = evaluate_holdout(model, timestamps, values)
    return {"model_path": str(output_model), "evaluation": evaluation}
