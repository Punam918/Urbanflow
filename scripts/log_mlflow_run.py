#!/usr/bin/env python3
"""Log an UrbanFlow JSON experiment report and configs to MLflow."""

from __future__ import annotations

import argparse
from pathlib import Path

from urbanflow.mlops import log_report_to_mlflow


def parse_tag(value: str) -> tuple[str, str]:
    key, separator, tag_value = value.partition("=")
    if not separator or not key.strip():
        raise argparse.ArgumentTypeError("tags must use KEY=VALUE format")
    return key.strip(), tag_value


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True, help="JSON experiment report")
    parser.add_argument("--experiment", default="urbanflow-ai", help="MLflow experiment name")
    parser.add_argument("--run-name", default=None)
    parser.add_argument("--tracking-uri", default=None)
    parser.add_argument("--config", action="append", type=Path, default=[], help="Config artifact; repeat as needed")
    parser.add_argument("--tag", action="append", type=parse_tag, default=[], help="MLflow tag in KEY=VALUE format")
    args = parser.parse_args()

    run_id = log_report_to_mlflow(
        args.report,
        experiment_name=args.experiment,
        run_name=args.run_name,
        tracking_uri=args.tracking_uri,
        config_paths=args.config,
        tags=dict(args.tag),
    )
    print(f"MLflow run ID: {run_id}")


if __name__ == "__main__":
    main()
