from __future__ import annotations

from collections import deque

import numpy as np

from urbanflow.domain.models import CongestionForecast, ForecastPoint, TrafficMetric


class OnlineCongestionForecaster:
    """Transparent EWMA-plus-trend baseline for live 5/10/15 minute forecasts."""

    def __init__(self, camera_id: str, history_size: int = 120, alpha: float = 0.25) -> None:
        self.camera_id = camera_id
        self.alpha = alpha
        self._history: deque[tuple[float, float, float]] = deque(maxlen=history_size)

    def update(self, metric: TrafficMetric) -> CongestionForecast:
        timestamp = metric.observed_at.timestamp()
        volume_per_min = metric.total_interval_count / max(metric.interval_s, 1e-6) * 60.0
        queue = metric.max_queue_length_m
        self._history.append((timestamp, volume_per_min, queue))
        volume_level, volume_slope = self._level_and_slope(index=1)
        queue_level, queue_slope = self._level_and_slope(index=2)
        points: list[ForecastPoint] = []
        for horizon_minutes in (5, 10, 15):
            horizon_s = horizon_minutes * 60.0
            predicted_volume = max(0.0, volume_level + volume_slope * horizon_s)
            predicted_queue = max(0.0, queue_level + queue_slope * horizon_s)
            congestion_score = float(
                np.clip(0.55 * predicted_queue / 50.0 + 0.45 * predicted_volume / 60.0, 0.0, 1.0)
            )
            points.append(
                ForecastPoint(
                    horizon_minutes=horizon_minutes,
                    predicted_volume=predicted_volume,
                    predicted_queue_length_m=predicted_queue,
                    congestion_score=congestion_score,
                )
            )
        return CongestionForecast(
            camera_id=self.camera_id,
            observed_at=metric.observed_at,
            model_version="ewma-trend-v1",
            points=points,
            details={
                "history_points": len(self._history),
                "baseline": True,
                "warning": "Replace with a trained and backtested model before operational use.",
            },
        )

    def _level_and_slope(self, index: int) -> tuple[float, float]:
        if not self._history:
            return 0.0, 0.0
        values = np.asarray([row[index] for row in self._history], dtype=float)
        level = float(values[0])
        for value in values[1:]:
            level = self.alpha * float(value) + (1.0 - self.alpha) * level
        if len(self._history) < 4:
            return level, 0.0
        recent = list(self._history)[-min(20, len(self._history)) :]
        times = np.asarray([row[0] for row in recent], dtype=float)
        targets = np.asarray([row[index] for row in recent], dtype=float)
        times -= times[0]
        denominator = float(np.sum((times - times.mean()) ** 2))
        slope = (
            float(np.sum((times - times.mean()) * (targets - targets.mean())) / denominator)
            if denominator > 1e-9
            else 0.0
        )
        max_slope = max(0.01, level / 300.0)
        return level, float(np.clip(slope, -max_slope, max_slope))
