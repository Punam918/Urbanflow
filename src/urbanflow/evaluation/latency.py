from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass(slots=True)
class LatencyRecorder:
    samples_ms: list[float] = field(default_factory=list)

    def add(self, latency_ms: float) -> None:
        self.samples_ms.append(float(latency_ms))

    def summary(self) -> dict[str, float | int]:
        if not self.samples_ms:
            return {"count": 0}
        values = np.asarray(self.samples_ms, dtype=float)
        return {
            "count": len(values),
            "mean_ms": float(values.mean()),
            "p50_ms": float(np.quantile(values, 0.50)),
            "p95_ms": float(np.quantile(values, 0.95)),
            "p99_ms": float(np.quantile(values, 0.99)),
            "max_ms": float(values.max()),
        }
