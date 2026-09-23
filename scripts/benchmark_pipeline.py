#!/usr/bin/env python3
from __future__ import annotations

import argparse
import asyncio
import json
import time
from pathlib import Path

import psutil

from urbanflow.events.bus import MemoryEventBus
from urbanflow.persistence.memory import MemoryRepository
from urbanflow.pipeline.runner import build_runner
from urbanflow.settings import Settings, load_camera_config


async def run_benchmark(config_path: Path, frames: int, output: Path) -> None:
    settings = Settings(
        database_url="memory://",
        artifact_dir=output.parent.parent,
        event_bus="memory",
        camera_config=config_path,
        snapshot_interval_s=10_000.0,
    )
    settings.ensure_directories()
    camera = load_camera_config(config_path)
    repository = MemoryRepository()
    bus = MemoryEventBus()
    await bus.start()
    runner = build_runner(
        settings,
        camera,
        bus,
        repository,
        realtime=False,
    )
    process = psutil.Process()
    rss_before = process.memory_info().rss
    cpu_before = process.cpu_times()
    started = time.perf_counter()
    await runner.run(max_frames=frames)
    elapsed = time.perf_counter() - started
    cpu_after = process.cpu_times()
    rss_after = process.memory_info().rss
    latest_metric = await repository.latest_metric(camera.id)
    latency = runner.latency_recorder.summary()
    report = {
        "config": str(config_path),
        "camera_id": camera.id,
        "frames": frames,
        "elapsed_s": elapsed,
        "sustained_fps": frames / elapsed if elapsed else 0.0,
        "throughput_fps": frames / elapsed if elapsed else 0.0,
        "latency_ms": {
            "count": int(latency.get("count", 0)),
            "mean": float(latency.get("mean_ms", 0.0)),
            "p50": float(latency.get("p50_ms", 0.0)),
            "p95": float(latency.get("p95_ms", 0.0)),
            "p99": float(latency.get("p99_ms", 0.0)),
            "max": float(latency.get("max_ms", 0.0)),
        },
        "rss_before_mb": rss_before / 1024**2,
        "rss_after_mb": rss_after / 1024**2,
        "rss_delta_mb": (rss_after - rss_before) / 1024**2,
        "cpu_user_s": cpu_after.user - cpu_before.user,
        "cpu_system_s": cpu_after.system - cpu_before.system,
        "latest_metric": latest_metric,
        "hardware": {
            "cpu_count_logical": psutil.cpu_count(),
            "memory_total_gb": psutil.virtual_memory().total / 1024**3,
        },
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    await bus.close()
    print(json.dumps(report, indent=2, default=str))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, default=Path("configs/cameras/synthetic_intersection.yaml"))
    parser.add_argument("--frames", type=int, default=300)
    parser.add_argument("--output", type=Path, default=Path("artifacts/reports/pipeline_benchmark.json"))
    args = parser.parse_args()
    asyncio.run(run_benchmark(args.config, args.frames, args.output))


if __name__ == "__main__":
    main()
