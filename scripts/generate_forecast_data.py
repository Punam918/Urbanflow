#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--days", type=int, default=21)
    parser.add_argument("--seed", type=int, default=17)
    parser.add_argument("--output", type=Path, default=Path("data/demo/forecast_training.csv"))
    args = parser.parse_args()
    rng = np.random.default_rng(args.seed)
    start = datetime(2026, 1, 1, tzinfo=UTC)
    minutes = args.days * 24 * 60
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=["timestamp", "volume_per_min", "queue_length_m", "occupancy"],
        )
        writer.writeheader()
        queue = 0.0
        for index in range(minutes):
            timestamp = start + timedelta(minutes=index)
            hour = timestamp.hour + timestamp.minute / 60.0
            morning = np.exp(-0.5 * ((hour - 8.0) / 1.6) ** 2)
            evening = np.exp(-0.5 * ((hour - 17.5) / 1.9) ** 2)
            weekend = 0.72 if timestamp.weekday() >= 5 else 1.0
            volume = max(0.0, weekend * (9.0 + 34.0 * morning + 39.0 * evening) + rng.normal(0, 3.0))
            service = 28.0
            queue = max(0.0, 0.88 * queue + max(0.0, volume - service) * 0.8 + rng.normal(0, 1.2))
            occupancy = float(np.clip(0.08 + volume / 85.0 + queue / 150.0, 0.0, 1.0))
            writer.writerow(
                {
                    "timestamp": timestamp.isoformat(),
                    "volume_per_min": f"{volume:.5f}",
                    "queue_length_m": f"{queue:.5f}",
                    "occupancy": f"{occupancy:.5f}",
                }
            )
    print(args.output)


if __name__ == "__main__":
    main()
