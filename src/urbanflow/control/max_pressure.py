from __future__ import annotations

from datetime import datetime

from urbanflow.analytics.queue import QueueStat
from urbanflow.domain.models import CameraConfig, ControlRecommendation


class MaxPressureController:
    """Advisory max-pressure controller with minimum-green and hysteresis safeguards."""

    def __init__(self, camera: CameraConfig) -> None:
        if camera.signal is None:
            raise ValueError("camera signal configuration is required")
        self.camera = camera
        self.signal = camera.signal
        self.current_phase_id: str | None = None
        self.phase_started_at: datetime | None = None

    def recommend(
        self,
        queues: dict[str, QueueStat],
        observed_at: datetime,
    ) -> ControlRecommendation:
        phase_pressures = {
            phase.id: sum(
                queues.get(lane_id, QueueStat(lane_id, 0, 0.0, [])).queue_length_m
                for lane_id in phase.served_lanes
            )
            for phase in self.signal.phases
        }
        best_phase = max(self.signal.phases, key=lambda phase: phase_pressures[phase.id])
        if self.current_phase_id is None:
            self.current_phase_id = best_phase.id
            self.phase_started_at = observed_at
        current = next(phase for phase in self.signal.phases if phase.id == self.current_phase_id)
        elapsed = (
            (observed_at - self.phase_started_at).total_seconds()
            if self.phase_started_at is not None
            else 0.0
        )
        selected = current
        reason = "minimum green safeguard"
        if elapsed >= current.minimum_green_s:
            current_pressure = phase_pressures[current.id]
            challenger_pressure = phase_pressures[best_phase.id]
            should_switch = (
                best_phase.id != current.id
                and challenger_pressure > max(1.0, current_pressure) * self.signal.hysteresis_ratio
            )
            if should_switch or elapsed >= current.maximum_green_s:
                selected = best_phase
                self.current_phase_id = selected.id
                self.phase_started_at = observed_at
                reason = "highest queue pressure with hysteresis satisfied"
            else:
                reason = "current phase retained by hysteresis"
        pressure = phase_pressures[selected.id]
        green_s = min(
            selected.maximum_green_s,
            max(selected.minimum_green_s, selected.minimum_green_s + pressure * 0.35),
        )
        return ControlRecommendation(
            camera_id=self.camera.id,
            intersection_id=self.signal.intersection_id,
            observed_at=observed_at,
            controller="max_pressure_advisory",
            current_phase_id=current.id,
            recommended_phase_id=selected.id,
            recommended_green_s=green_s,
            phase_pressures=phase_pressures,
            reason=reason,
            simulation_only=True,
            safeguards={
                "minimum_green_s": selected.minimum_green_s,
                "maximum_green_s": selected.maximum_green_s,
                "yellow_s": selected.yellow_s,
                "all_red_s": selected.all_red_s,
                "hysteresis_ratio": self.signal.hysteresis_ratio,
                "operator_approval_required": True,
            },
        )
