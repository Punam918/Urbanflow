#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="Export an Ultralytics detector to ONNX.")
    parser.add_argument("--weights", "--model", dest="weights", default="yolo11n.pt")
    parser.add_argument("--image-size", type=int, default=640)
    parser.add_argument("--opset", type=int, default=17)
    parser.add_argument("--dynamic", action="store_true")
    parser.add_argument("--half", action="store_true")
    parser.add_argument("--output-dir", type=Path, default=Path("artifacts/models"))
    parser.add_argument("--output", type=Path, default=None, help="Optional exact destination path.")
    args = parser.parse_args()
    try:
        from ultralytics import YOLO
    except ImportError as exc:
        raise SystemExit("Install ML extras first: uv sync --extra ml") from exc
    args.output_dir.mkdir(parents=True, exist_ok=True)
    model = YOLO(args.weights)
    exported = Path(
        model.export(
            format="onnx",
            imgsz=args.image_size,
            opset=args.opset,
            dynamic=args.dynamic,
            half=args.half,
            simplify=True,
        )
    )
    destination = args.output or (args.output_dir / exported.name)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if exported.resolve() != destination.resolve():
        exported.replace(destination)
    print(destination)


if __name__ == "__main__":
    main()
