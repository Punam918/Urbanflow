#!/usr/bin/env python3
from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import subprocess
import time
from pathlib import Path

import numpy as np
import psutil

from urbanflow.domain.models import DetectorConfig
from urbanflow.ingestion.base import VideoSource
from urbanflow.ingestion.opencv_source import OpenCVSource
from urbanflow.ingestion.synthetic import SyntheticIntersectionSource
from urbanflow.vision.detector import create_detector


def gpu_memory_mb() -> float | None:
    try:
        completed = subprocess.run(
            [
                "nvidia-smi",
                "--query-compute-apps=pid,used_memory",
                "--format=csv,noheader,nounits",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        current_pid = os.getpid()
        values = []
        for line in completed.stdout.splitlines():
            if not line.strip():
                continue
            pid_text, memory_text = (part.strip() for part in line.split(",", 1))
            if int(pid_text) == current_pid:
                values.append(float(memory_text))
        return sum(values) if values else 0.0
    except (FileNotFoundError, subprocess.CalledProcessError, ValueError):
        return None


def build_source(args: argparse.Namespace) -> VideoSource:
    if args.input is not None:
        return OpenCVSource(
            camera_id="benchmark-camera",
            uri=str(args.input),
            fps_hint=30.0,
            loop=args.loop_input,
        )
    return SyntheticIntersectionSource(
        camera_id="benchmark-camera",
        fps=30.0,
        realtime=False,
        duration_s=(args.warmup + args.frames + 5) / 30.0,
    )


async def benchmark(args: argparse.Namespace) -> dict[str, object]:
    detector = create_detector(
        DetectorConfig(
            backend=args.backend,
            model=args.model,
            image_size=args.image_size,
            device=args.device,
            synthetic_miss_rate=0.0,
            synthetic_position_noise_px=0.0,
        )
    )
    source = build_source(args)
    latencies_ms: list[float] = []
    detections_per_frame: list[int] = []
    process = psutil.Process()
    start_rss = process.memory_info().rss
    index = 0
    started_total = time.perf_counter()
    try:
        async for frame in source:
            started = time.perf_counter()
            detections = await detector.detect(frame)
            latency_ms = (time.perf_counter() - started) * 1_000.0
            if index >= args.warmup:
                latencies_ms.append(latency_ms)
                detections_per_frame.append(len(detections))
            index += 1
            if len(latencies_ms) >= args.frames:
                break
    finally:
        await source.close()
    wall_time_s = time.perf_counter() - started_total
    values = np.asarray(latencies_ms, dtype=float)
    if values.size == 0:
        raise RuntimeError("No measured frames were produced; check the input source and warm-up count")
    return {
        "backend": args.backend,
        "model": args.model,
        "input": str(args.input) if args.input is not None else "synthetic://intersection",
        "device": args.device,
        "image_size": args.image_size,
        "warmup_frames": min(args.warmup, index),
        "measured_frames": len(values),
        "mean_detections_per_frame": float(np.mean(detections_per_frame)),
        "mean_latency_ms": float(values.mean()),
        "p50_latency_ms": float(np.quantile(values, 0.50)),
        "p95_latency_ms": float(np.quantile(values, 0.95)),
        "p99_latency_ms": float(np.quantile(values, 0.99)),
        "inference_only_fps": float(1_000.0 / values.mean()),
        "wall_clock_fps": float(len(values) / wall_time_s) if wall_time_s else 0.0,
        "rss_delta_mb": (process.memory_info().rss - start_rss) / 1024**2,
        "gpu_memory_mb": gpu_memory_mb(),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "cpu_count_logical": psutil.cpu_count(),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--backend", choices=["synthetic", "ultralytics", "onnx"], default="synthetic")
    parser.add_argument("--model", default="yolo11n.pt")
    parser.add_argument("--input", type=Path, default=None, help="Video file. Omit for synthetic frames.")
    parser.add_argument("--loop-input", action="store_true")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--image-size", type=int, default=640)
    parser.add_argument("--warmup", type=int, default=50)
    parser.add_argument("--frames", type=int, default=500)
    parser.add_argument("--output", type=Path, default=Path("artifacts/reports/inference_benchmark.json"))
    args = parser.parse_args()
    report = asyncio.run(benchmark(args))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
