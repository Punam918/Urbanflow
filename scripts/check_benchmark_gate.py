#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--max-p95-ms", type=float, required=True)
    parser.add_argument("--min-fps", type=float, required=True)
    args = parser.parse_args()
    report = json.loads(args.report.read_text(encoding="utf-8"))
    p95_ms = float(report["latency_ms"]["p95"])
    fps = float(report["throughput_fps"])
    failures: list[str] = []
    if p95_ms > args.max_p95_ms:
        failures.append(f"p95 latency {p95_ms:.2f} ms > {args.max_p95_ms:.2f} ms")
    if fps < args.min_fps:
        failures.append(f"throughput {fps:.2f} FPS < {args.min_fps:.2f} FPS")
    if failures:
        raise SystemExit("Benchmark gate failed: " + "; ".join(failures))
    print(f"Benchmark gate passed: p95={p95_ms:.2f} ms, throughput={fps:.2f} FPS")


if __name__ == "__main__":
    main()
