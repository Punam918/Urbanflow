#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import cv2
import numpy as np


def cache_detections(video: Path, weights: str, image_size: int, cache: Path) -> dict[str, object]:
    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise SystemExit("Install ML extras first: uv sync --extra ml") from exc
    model = YOLO(weights)
    capture = cv2.VideoCapture(str(video))
    fps = capture.get(cv2.CAP_PROP_FPS) or 30.0
    detections: list[np.ndarray] = []
    frame_count = 0
    while True:
        ok, frame = capture.read()
        if not ok:
            break
        result = model.predict(frame, imgsz=image_size, conf=0.20, iou=0.55, verbose=False)[0]
        if result.boxes is None:
            array = np.empty((0, 6), dtype=np.float32)
        else:
            array = np.column_stack(
                [
                    result.boxes.xyxy.detach().cpu().numpy(),
                    result.boxes.conf.detach().cpu().numpy(),
                    result.boxes.cls.detach().cpu().numpy(),
                ]
            ).astype(np.float32)
        detections.append(array)
        frame_count += 1
    capture.release()
    cache.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(cache, detections=np.asarray(detections, dtype=object), fps=fps)
    return {"frames": frame_count, "fps": fps, "cache": str(cache), "weights": weights}


def run_tracker(
    video: Path,
    cache: Path,
    tracker_name: str,
    reid_weights: str | None,
    device: str,
    output_dir: Path,
) -> dict[str, object]:
    try:
        from boxmot.trackers.registry import create_tracker
    except ImportError as exc:
        raise SystemExit("Install ML extras first: uv sync --extra ml") from exc
    kwargs: dict[str, object] = {"device": device, "half": device != "cpu"}
    if reid_weights and tracker_name != "bytetrack":
        kwargs["reid_weights"] = reid_weights
    tracker = create_tracker(tracker_name, **kwargs)
    cached = np.load(cache, allow_pickle=True)
    detections = cached["detections"]
    capture = cv2.VideoCapture(str(video))
    output_dir.mkdir(parents=True, exist_ok=True)
    mot_file = output_dir / f"{tracker_name}.txt"
    latencies: list[float] = []
    frame_index = 0
    with mot_file.open("w", encoding="utf-8") as handle:
        while True:
            ok, frame = capture.read()
            if not ok or frame_index >= len(detections):
                break
            dets = np.asarray(detections[frame_index], dtype=np.float32)
            started = time.perf_counter()
            tracks = np.asarray(tracker.update(dets, frame))
            latencies.append((time.perf_counter() - started) * 1_000.0)
            if tracks.size:
                tracks = tracks.reshape(-1, tracks.shape[-1])
                for row in tracks:
                    x1, y1, x2, y2, track_id, confidence = row[:6]
                    handle.write(
                        f"{frame_index + 1},{int(track_id)},{x1:.3f},{y1:.3f},"
                        f"{x2 - x1:.3f},{y2 - y1:.3f},{confidence:.5f},-1,-1,-1\n"
                    )
            frame_index += 1
    capture.release()
    values = np.asarray(latencies, dtype=float)
    return {
        "tracker": tracker_name,
        "frames": frame_index,
        "prediction_file": str(mot_file),
        "mean_tracker_latency_ms": float(values.mean()) if values.size else None,
        "p95_tracker_latency_ms": float(np.quantile(values, 0.95)) if values.size else None,
        "tracker_only_fps": float(1_000.0 / values.mean()) if values.size else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Compare trackers with one frozen detector-output cache."
    )
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--weights", "--detector", dest="weights", default="yolo11s.pt")
    parser.add_argument("--image-size", type=int, default=960)
    parser.add_argument("--trackers", nargs="+", default=["bytetrack", "botsort", "deepocsort"])
    parser.add_argument("--reid-weights", default="osnet_x0_25_msmt17.pt")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/experiments/tracker-comparison"))
    parser.add_argument("--reuse-cache", action="store_true")
    args = parser.parse_args()
    cache = args.output_dir / "detections.npz"
    manifest: dict[str, object] = {
        "video": str(args.video),
        "detector": args.weights,
        "image_size": args.image_size,
        "fairness_rule": "All trackers consume the same cached detections.",
    }
    if not args.reuse_cache or not cache.exists():
        manifest["detection_cache"] = cache_detections(
            args.video,
            args.weights,
            args.image_size,
            cache,
        )
    manifest["trackers"] = [
        run_tracker(
            args.video,
            cache,
            tracker,
            args.reid_weights,
            args.device,
            args.output_dir,
        )
        for tracker in args.trackers
    ]
    manifest_path = args.output_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(manifest_path)


if __name__ == "__main__":
    main()
