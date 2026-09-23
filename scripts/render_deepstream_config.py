#!/usr/bin/env python3
from __future__ import annotations

import argparse
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--template", type=Path, default=Path("configs/deepstream/deepstream_app.template.txt"))
    parser.add_argument("--output", type=Path, default=Path("artifacts/deepstream/deepstream_app.txt"))
    parser.add_argument("--source-uri", required=True)
    parser.add_argument("--engine-file", required=True)
    parser.add_argument("--labels-file", required=True)
    parser.add_argument("--kafka-connection", default="localhost;9092")
    parser.add_argument("--topic", default="urbanflow.deepstream-objects.v1")
    args = parser.parse_args()
    text = args.template.read_text(encoding="utf-8")
    replacements = {
        "{{SOURCE_URI}}": args.source_uri,
        "{{ENGINE_FILE}}": args.engine_file,
        "{{LABELS_FILE}}": args.labels_file,
        "{{KAFKA_CONNECTION}}": args.kafka_connection,
        "{{KAFKA_TOPIC}}": args.topic,
    }
    for placeholder, value in replacements.items():
        text = text.replace(placeholder, value)
    if "{{" in text:
        raise SystemExit("Unresolved template placeholder remains")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(text, encoding="utf-8")
    print(args.output)


if __name__ == "__main__":
    main()
