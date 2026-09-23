from __future__ import annotations

from datetime import UTC, datetime, timedelta

from urbanflow.control.simulator import QueueSimulationConfig, compare_controllers
from urbanflow.domain.models import TrafficMetric
from urbanflow.forecasting.baseline import OnlineCongestionForecaster


def _metric(observed_at: datetime, volume: int, queue: float) -> TrafficMetric:
    return TrafficMetric(
        camera_id="camera",
        observed_at=observed_at,
        interval_s=60,
        lane_metrics=[],
        active_tracks=volume,
        total_interval_count=volume,
        average_speed_kph=20.0,
        max_queue_length_m=queue,
        processing_latency_ms=10.0,
        source_fps=15.0,
        processing_fps=30.0,
    )


def test_forecaster_emits_three_horizons() -> None:
    forecaster = OnlineCongestionForecaster("camera")
    start = datetime.now(UTC)
    forecast = None
    for index in range(8):
        forecast = forecaster.update(
            _metric(start + timedelta(minutes=index), volume=10 + index, queue=5 + index * 2)
        )
    assert forecast is not None
    assert [point.horizon_minutes for point in forecast.points] == [5, 10, 15]
    assert all(0.0 <= point.congestion_score <= 1.0 for point in forecast.points)


def test_control_simulation_reports_every_seed() -> None:
    report = compare_controllers(QueueSimulationConfig(duration_s=120), [1, 2, 3])
    assert len(report["runs"]) == 6
    assert set(report["aggregate"]) == {"fixed", "max_pressure"}
    assert isinstance(report["relative_delay_change"], float)
