from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True, slots=True)
class SumoMapping:
    traffic_light_id: str
    phase_index_by_id: dict[str, int]
    lane_ids_by_camera_lane: dict[str, list[str]]


class SumoTraCIAdapter:
    """Thin optional adapter; SUMO remains an isolated simulation boundary."""

    def __init__(self, mapping: SumoMapping) -> None:
        self.mapping = mapping
        self._traci: Any | None = None

    def start(self, sumo_binary: str, config_file: str | Path, seed: int) -> None:
        try:
            import traci
        except ImportError as exc:
            raise RuntimeError(
                "SUMO TraCI is unavailable. Install SUMO and expose its tools on PYTHONPATH."
            ) from exc
        traci.start([sumo_binary, "-c", str(config_file), "--seed", str(seed), "--no-step-log"])
        self._traci = traci

    def step(self) -> None:
        if self._traci is None:
            raise RuntimeError("SUMO adapter has not been started")
        self._traci.simulationStep()

    def queue_lengths(self) -> dict[str, float]:
        if self._traci is None:
            raise RuntimeError("SUMO adapter has not been started")
        output: dict[str, float] = {}
        for camera_lane, sumo_lanes in self.mapping.lane_ids_by_camera_lane.items():
            output[camera_lane] = float(
                sum(self._traci.lane.getLastStepHaltingNumber(lane_id) for lane_id in sumo_lanes)
            )
        return output

    def apply_phase(self, phase_id: str) -> None:
        if self._traci is None:
            raise RuntimeError("SUMO adapter has not been started")
        self._traci.trafficlight.setPhase(
            self.mapping.traffic_light_id,
            self.mapping.phase_index_by_id[phase_id],
        )

    def close(self) -> None:
        if self._traci is not None:
            self._traci.close()
            self._traci = None
