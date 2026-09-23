from __future__ import annotations

import asyncio
import csv
import json
from pathlib import Path
from typing import Annotated

import typer
import uvicorn

from urbanflow.api.app import create_app
from urbanflow.control.simulator import QueueSimulationConfig, compare_controllers
from urbanflow.events.bus import create_event_bus
from urbanflow.forecasting.ridge import train_from_csv
from urbanflow.logging import configure_logging
from urbanflow.mlops import log_report_to_mlflow
from urbanflow.persistence.factory import create_storage
from urbanflow.pipeline.runner import MultiCameraSupervisor, build_runner
from urbanflow.settings import Settings, load_camera_configs
from urbanflow.vision.calibration import estimate_homography, write_calibration_yaml
from urbanflow.vision.reid import CrossCameraMatcher

app = typer.Typer(
    name="urbanflow",
    help="UrbanFlow AI traffic-intelligence platform CLI.",
    no_args_is_help=True,
)


def _settings_with_overrides(
    config: Path | None = None,
    event_bus: str | None = None,
    database_url: str | None = None,
) -> Settings:
    values: dict[str, object] = {}
    if config is not None:
        values["camera_config"] = config
    if event_bus is not None:
        values["event_bus"] = event_bus
    if database_url is not None:
        values["database_url"] = database_url
    settings = Settings(**values)
    settings.ensure_directories()
    return settings


@app.command()
def serve(
    config: Annotated[Path | None, typer.Option("--config", exists=True, dir_okay=False)] = None,
    demo: Annotated[bool, typer.Option("--demo", help="Run configured pipelines inside the API process.")] = False,
    host: Annotated[str, typer.Option()] = "127.0.0.1",
    port: Annotated[int, typer.Option(min=1, max=65535)] = 8000,
    event_bus: Annotated[str | None, typer.Option("--event-bus")] = None,
    database_url: Annotated[str | None, typer.Option("--database-url")] = None,
    reload: Annotated[bool, typer.Option(help="Use Uvicorn auto-reload for API development.")] = False,
) -> None:
    """Start FastAPI, WebSocket live updates, and optionally demo pipelines."""
    settings = _settings_with_overrides(config, event_bus, database_url)
    configure_logging(settings.log_level, settings.json_logs)
    cameras = load_camera_configs(settings.camera_config)
    api = create_app(settings, cameras, start_demo=demo)
    uvicorn.run(api, host=host, port=port, reload=reload, log_config=None)


async def _run_worker(
    settings: Settings,
    max_frames: int | None,
    realtime: bool,
    duration_s: float | None,
    output_video: Path | None,
    detector_backend: str | None,
    tracker_backend: str | None,
) -> None:
    cameras = load_camera_configs(settings.camera_config)
    updated_cameras = []
    for camera in cameras:
        detector = camera.detector.model_copy(
            update={"backend": detector_backend} if detector_backend else {}
        )
        tracker = camera.tracker.model_copy(
            update={"backend": tracker_backend} if tracker_backend else {}
        )
        updated_cameras.append(camera.model_copy(update={"detector": detector, "tracker": tracker}))
    storage = await create_storage(settings.database_url)
    repository = storage.repository
    event_bus = create_event_bus(settings, group_suffix="worker")
    await event_bus.start()
    reid = CrossCameraMatcher() if settings.reid_enabled else None
    runners = []
    for index, camera in enumerate(updated_cameras):
        camera_output = output_video
        if output_video is not None and len(updated_cameras) > 1:
            camera_output = output_video.with_name(
                f"{output_video.stem}_{camera.id}{output_video.suffix}"
            )
        runners.append(
            build_runner(
                settings,
                camera,
                event_bus,
                repository,
                realtime=realtime,
                duration_s=duration_s,
                reid_matcher=reid,
                output_video=camera_output,
            )
        )
    supervisor = MultiCameraSupervisor(runners)
    try:
        await supervisor.run(max_frames=max_frames)
    finally:
        await supervisor.close()
        await event_bus.close()
        await storage.close()


@app.command("run")
def run_pipeline(
    config: Annotated[Path, typer.Option("--config", exists=True, dir_okay=False)] = Path(
        "configs/cameras/synthetic_intersection.yaml"
    ),
    max_frames: Annotated[int | None, typer.Option(min=1)] = None,
    duration_s: Annotated[float | None, typer.Option(min=0.1)] = None,
    realtime: Annotated[bool, typer.Option("--realtime/--no-realtime")] = True,
    output_video: Annotated[Path | None, typer.Option("--output-video")] = None,
    detector: Annotated[str | None, typer.Option("--detector")] = None,
    tracker: Annotated[str | None, typer.Option("--tracker")] = None,
    event_bus: Annotated[str | None, typer.Option("--event-bus")] = None,
    database_url: Annotated[str | None, typer.Option("--database-url")] = None,
) -> None:
    """Run one or more camera pipelines without the API server."""
    settings = _settings_with_overrides(config, event_bus, database_url)
    configure_logging(settings.log_level, settings.json_logs)
    asyncio.run(
        _run_worker(
            settings=settings,
            max_frames=max_frames,
            realtime=realtime,
            duration_s=duration_s,
            output_video=output_video,
            detector_backend=detector,
            tracker_backend=tracker,
        )
    )


@app.command("simulate-control")
def simulate_control(
    seeds: Annotated[int, typer.Option(min=2, max=1_000)] = 30,
    duration_s: Annotated[int, typer.Option(min=60)] = 1800,
    output: Annotated[Path, typer.Option()] = Path("artifacts/reports/control_simulation.json"),
) -> None:
    """Compare fixed timing and max-pressure over multiple stochastic seeds."""
    config = QueueSimulationConfig(duration_s=duration_s)
    report = compare_controllers(config, list(range(seeds)))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    typer.echo(f"Wrote {output}")


@app.command("calibrate")
def calibrate(
    correspondences: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
    output: Annotated[Path, typer.Option()] = Path("artifacts/calibration.yaml"),
) -> None:
    """Estimate image-to-road homography from a CSV of point correspondences."""
    image_points: list[tuple[float, float]] = []
    world_points: list[tuple[float, float]] = []
    with correspondences.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            image_points.append((float(row["image_x"]), float(row["image_y"])))
            world_points.append((float(row["world_x"]), float(row["world_y"])))
    homography, error = estimate_homography(image_points, world_points)
    output.parent.mkdir(parents=True, exist_ok=True)
    write_calibration_yaml(output, homography, error)
    typer.echo(f"Wrote {output}; mean reprojection error={error:.4f} px")


@app.command("train-forecast")
def train_forecast(
    input_csv: Annotated[Path, typer.Option(exists=True, dir_okay=False)],
    target: Annotated[str, typer.Option()] = "queue_length_m",
    output: Annotated[Path, typer.Option()] = Path("artifacts/models/forecast.json"),
    interval_s: Annotated[float, typer.Option(min=1.0)] = 60.0,
    lags: Annotated[int, typer.Option(min=2)] = 12,
) -> None:
    """Train and holdout-evaluate the transparent ridge autoregressive baseline."""
    output.parent.mkdir(parents=True, exist_ok=True)
    report = train_from_csv(input_csv, output, target, interval_s=interval_s, lags=lags)
    report_path = output.with_suffix(".evaluation.json")
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    typer.echo(f"Wrote {output} and {report_path}")


@app.command("log-mlflow")
def log_mlflow(
    report: Annotated[Path, typer.Option("--report", exists=True, dir_okay=False)],
    experiment: Annotated[str, typer.Option("--experiment")] = "urbanflow-ai",
    run_name: Annotated[str | None, typer.Option("--run-name")] = None,
    tracking_uri: Annotated[str | None, typer.Option("--tracking-uri")] = None,
    config: Annotated[list[Path] | None, typer.Option("--config", exists=True, dir_okay=False)] = None,
    tag: Annotated[list[str] | None, typer.Option("--tag", help="MLflow tag in KEY=VALUE format.")] = None,
) -> None:
    """Log a completed JSON report and related configs to optional MLflow."""
    tags: dict[str, str] = {}
    for item in tag or []:
        key, separator, value = item.partition("=")
        if not separator or not key.strip():
            raise typer.BadParameter("tags must use KEY=VALUE format", param_hint="--tag")
        tags[key.strip()] = value
    run_id = log_report_to_mlflow(
        report,
        experiment_name=experiment,
        run_name=run_name,
        tracking_uri=tracking_uri,
        config_paths=config or [],
        tags=tags,
    )
    typer.echo(f"MLflow run ID: {run_id}")


@app.command("generate-demo-video")
def generate_demo_video(
    output: Annotated[Path, typer.Option()] = Path("artifacts/urbanflow_demo.mp4"),
    duration_s: Annotated[float, typer.Option(min=1.0)] = 35.0,
) -> None:
    """Render a self-contained synthetic demonstration video."""
    settings = _settings_with_overrides(
        config=Path("configs/cameras/synthetic_intersection.yaml"),
        event_bus="memory",
    )
    configure_logging(settings.log_level, settings.json_logs)
    asyncio.run(
        _run_worker(
            settings=settings,
            max_frames=None,
            realtime=False,
            duration_s=duration_s,
            output_video=output,
            detector_backend="synthetic",
            tracker_backend="iou",
        )
    )
    typer.echo(f"Wrote {output}")
