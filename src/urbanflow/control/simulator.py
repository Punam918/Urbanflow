from __future__ import annotations

from dataclasses import asdict, dataclass
from statistics import mean, pstdev
from typing import Literal

import numpy as np


@dataclass(frozen=True, slots=True)
class QueueSimulationConfig:
    duration_s: int = 1800
    step_s: float = 1.0
    ns_arrival_rate_veh_s: float = 0.28
    ew_arrival_rate_veh_s: float = 0.34
    service_rate_veh_s: float = 0.55
    fixed_phase_s: float = 30.0
    min_green_s: float = 8.0
    max_green_s: float = 40.0
    switch_lost_time_s: float = 4.0


@dataclass(frozen=True, slots=True)
class QueueSimulationResult:
    seed: int
    controller: str
    total_delay_vehicle_s: float
    mean_queue: float
    max_queue: float
    throughput: float
    switches: int


def simulate(
    config: QueueSimulationConfig,
    seed: int,
    controller: Literal["fixed", "max_pressure"],
) -> QueueSimulationResult:
    rng = np.random.default_rng(seed)
    queues = np.zeros(2, dtype=float)
    phase = 0
    phase_elapsed = 0.0
    lost_time_remaining = 0.0
    total_delay = 0.0
    queue_samples: list[float] = []
    departed = 0.0
    switches = 0
    steps = int(config.duration_s / config.step_s)
    for _ in range(steps):
        arrivals = np.asarray(
            [
                rng.poisson(config.ns_arrival_rate_veh_s * config.step_s),
                rng.poisson(config.ew_arrival_rate_veh_s * config.step_s),
            ],
            dtype=float,
        )
        queues += arrivals
        total_delay += float(queues.sum()) * config.step_s
        queue_samples.append(float(queues.sum()))

        if lost_time_remaining > 0.0:
            lost_time_remaining = max(0.0, lost_time_remaining - config.step_s)
        else:
            capacity = config.service_rate_veh_s * config.step_s
            discharge = min(queues[phase], capacity)
            queues[phase] -= discharge
            departed += discharge

        phase_elapsed += config.step_s
        next_phase = phase
        if controller == "fixed" and phase_elapsed >= config.fixed_phase_s:
            next_phase = 1 - phase
        elif controller == "max_pressure":
            challenger = int(np.argmax(queues))
            if phase_elapsed >= config.max_green_s:
                next_phase = challenger
            elif phase_elapsed >= config.min_green_s and queues[challenger] > queues[phase] * 1.15 + 1.0:
                next_phase = challenger
        if next_phase != phase:
            phase = next_phase
            phase_elapsed = 0.0
            lost_time_remaining = config.switch_lost_time_s
            switches += 1

    return QueueSimulationResult(
        seed=seed,
        controller=controller,
        total_delay_vehicle_s=total_delay,
        mean_queue=mean(queue_samples),
        max_queue=max(queue_samples, default=0.0),
        throughput=departed,
        switches=switches,
    )


def bootstrap_ci(values: list[float], seed: int = 123, samples: int = 2_000) -> tuple[float, float]:
    if not values:
        return (0.0, 0.0)
    rng = np.random.default_rng(seed)
    array = np.asarray(values, dtype=float)
    means = np.asarray(
        [float(rng.choice(array, size=len(array), replace=True).mean()) for _ in range(samples)]
    )
    return (float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975)))


def compare_controllers(
    config: QueueSimulationConfig,
    seeds: list[int],
) -> dict[str, object]:
    results = [
        simulate(config, seed=seed, controller=controller)
        for controller in ("fixed", "max_pressure")
        for seed in seeds
    ]
    summary: dict[str, object] = {"config": asdict(config), "runs": [asdict(result) for result in results]}
    aggregates: dict[str, object] = {}
    for controller in ("fixed", "max_pressure"):
        subset = [result for result in results if result.controller == controller]
        delay = [result.total_delay_vehicle_s for result in subset]
        queue = [result.mean_queue for result in subset]
        aggregates[controller] = {
            "total_delay_mean": mean(delay),
            "total_delay_std": pstdev(delay),
            "total_delay_ci95": bootstrap_ci(delay),
            "mean_queue_mean": mean(queue),
            "throughput_mean": mean(result.throughput for result in subset),
            "switches_mean": mean(result.switches for result in subset),
        }
    summary["aggregate"] = aggregates
    fixed_summary = aggregates["fixed"]
    adaptive_summary = aggregates["max_pressure"]
    assert isinstance(fixed_summary, dict)
    assert isinstance(adaptive_summary, dict)
    fixed_delay = float(fixed_summary["total_delay_mean"])
    adaptive_delay = float(adaptive_summary["total_delay_mean"])
    summary["relative_delay_change"] = (
        (adaptive_delay - fixed_delay) / fixed_delay if fixed_delay > 0 else 0.0
    )
    return summary
