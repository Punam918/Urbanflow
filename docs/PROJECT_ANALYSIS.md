# UrbanFlow AI Project Analysis

This document is a deep technical walkthrough of the `urbanflow-ai` repository.
It explains what the project does, how the major subsystems fit together, what happens at runtime, where data moves, and which parts are implemented as real algorithms versus synthetic or baseline logic.

This is an extensive engineering report, not a marketing summary. It is intended to answer questions like:

- what starts the system,
- how frames move through the pipeline,
- where outputs are persisted,
- how the web dashboard gets its data,
- what is synthetic versus model-based,
- where privacy boundaries are enforced,
- and which pieces are still clearly experimental.

## 1. Executive Summary

UrbanFlow AI is a traffic-intelligence platform built around multi-camera video processing, analytics, forecasting, and simulation-only signal-control advisory. The repository contains both backend and frontend code, plus docs, tests, deployment assets, and generated artifacts.

At a high level:

- video enters through either a synthetic intersection generator or an OpenCV-based file/RTSP source,
- detections are produced by one of several detector backends,
- detections are associated into tracks,
- tracks are projected into road space when calibration exists,
- analytics compute queue lengths, speeds, dwell time, incidents, and drift checks,
- metrics, alerts, forecasts, and control recommendations are persisted and published as versioned events,
- the FastAPI app serves APIs and WebSocket updates,
- the React dashboard consumes those APIs and shows the operational state,
- redaction and audit layers try to keep the system on the safe side,
- and the control outputs are explicitly advisory and simulation-only.

The important design truth is that this repository is not a single monolithic ML model. It is a platform:

- some parts are learned-model wrappers,
- some are classical algorithms,
- some are synthetic test harnesses,
- and some are pure operational plumbing.

## 2. Repository Shape

The core application lives in `src/urbanflow/`. The surrounding project includes:

- `web/` for the React dashboard,
- `docs/` for architecture, validation, privacy, and roadmap material,
- `scripts/` for training, benchmarking, export, and evaluation helpers,
- `tests/` for unit and integration coverage,
- `configs/` for cameras, experiments, SUMO, and DeepStream templates,
- `infra/` for Docker, Prometheus, Grafana, and Helm,
- `artifacts/` for generated outputs such as reports, snapshots, demo video, and benchmark files.

Major backend areas:

- `ingestion/` — frame sources,
- `vision/` — detection, tracking, calibration, rendering, and ReID,
- `analytics/` — lane assignment, queue estimation, incident detection, trajectories, drift, and aggregation,
- `forecasting/` — online baseline and ridge autoregression,
- `control/` — signal advisories and simulator,
- `privacy/` — redaction and ANPR tokenization,
- `persistence/` — memory and database repositories,
- `events/` — event envelope and bus,
- `api/` — FastAPI app and WebSocket relay,
- `pipeline/` — orchestrated camera worker loop,
- `evaluation/` — latency and report helpers,
- `observability/` — metrics and tracing hooks,
- `mlops/` — optional MLflow logging,
- `review/` — review item generation and CVAT export,
- `edge/` — DeepStream bridge.

## 3. Core Design Principle

The repository is organized around a single principle: separate perception, semantics, and decision support.

That means:

- the detector does not need to know about queue estimation,
- the tracker does not need to know about the dashboard,
- the analytics engine does not need to know whether detections came from synthetic truth, YOLO, or ONNX,
- the API does not need to know how a queue was estimated,
- and the UI does not need to know whether the upstream event arrived from memory, Kafka, or a demo worker.

This separation is why the project can present multiple runtime profiles:

- a zero-download synthetic demo,
- a portable OpenCV + model-backed path,
- and a DeepStream-oriented edge path.

## 4. Top-Level Entry Points

The project exposes a CLI and an API.

### 4.1 CLI entry point

The executable command is defined in `pyproject.toml` and points to `urbanflow.cli:app`.

The CLI includes commands for:

- `serve` — run the FastAPI app, optionally with demo pipelines in the same process,
- `run` — run one or more camera pipelines without the API,
- `simulate-control` — compare fixed timing and max-pressure in a simulator,
- `calibrate` — estimate a homography from point correspondences,
- `train-forecast` — train and evaluate the ridge baseline on a CSV,
- `log-mlflow` — log a report and configs to MLflow,
- `generate-demo-video` — render a synthetic demo MP4.

The CLI is not just a convenience wrapper. It is the operational control plane for the repository’s major demo and evaluation workflows.

### 4.2 API entry point

The FastAPI app is created in `src/urbanflow/api/app.py`.

It serves:

- health checks,
- camera listings,
- snapshots,
- latest metrics,
- metric history,
- alerts,
- forecasts,
- control recommendations,
- review items,
- review export,
- a live WebSocket feed.

### 4.3 Frontend entry point

The dashboard is rooted in `web/src/main.tsx`, which mounts `web/src/App.tsx`.

The React app uses the API and WebSocket feed to present:

- KPI cards,
- a camera snapshot panel,
- a camera map,
- a traffic chart,
- an incident feed,
- and a signal advisory panel.

## 5. Settings and Configuration

Configuration is centralized in `src/urbanflow/settings.py`.

Important settings include:

- `environment`
- `log_level`
- `json_logs`
- `database_url`
- `event_bus`
- `kafka_bootstrap_servers`
- `kafka_group_id`
- `artifact_dir`
- `camera_config`
- `cors_origins`
- `api_key`
- `metrics_interval_s`
- `snapshot_interval_s`
- `review_confidence_threshold`
- `anpr_enabled`
- `anpr_backend`
- `anpr_hmac_key`
- `reid_enabled`
- `otel_enabled`
- `otel_endpoint`
- `kafka_auto_offset_reset`

The settings object uses `pydantic-settings`, so environment variables and `.env` files can override defaults.

The default runtime posture is intentionally conservative:

- in-memory storage,
- memory event bus,
- synthetic camera config,
- ANPR disabled,
- ReID disabled,
- OpenTelemetry disabled.

That default profile is useful because it runs without external infrastructure.

## 6. Domain Models

The domain layer is defined primarily in `src/urbanflow/domain/models.py`.

This file is important because almost every subsystem shares its models.

### 6.1 Geometry

There are core geometry primitives:

- `BBox`
- `Point`
- `Polygon`

`BBox` includes:

- width and height,
- area,
- center,
- bottom center,
- clipping,
- IoU computation.

These utilities are central to detection, tracking, queue estimation, redaction, and rendering.

### 6.2 Object categories

The platform defines object classes such as:

- person,
- bicycle,
- car,
- motorcycle,
- bus,
- truck,
- license plate,
- other.

The `VEHICLE_CLASSES` set is used in downstream logic where vehicles need to be separated from vulnerable road users or non-vehicle objects.

### 6.3 Detections and tracks

`Detection` represents a per-frame detection with:

- `bbox`,
- `label`,
- `class_id`,
- `confidence`,
- optional `embedding`,
- optional `attributes`.

`TrackedObject` represents a temporal identity with:

- `track_id`,
- optional `global_id`,
- `bbox`,
- `label`,
- `class_id`,
- `confidence`,
- `image_position`,
- optional `world_position`,
- optional `velocity_mps`,
- optional `speed_kph`,
- `lane_id`,
- `is_stopped`,
- `age_s`,
- `dwell_s`,
- optional `embedding`,
- extra `attributes`.

This is the object that crosses the boundary from vision into analytics.

### 6.4 Camera configuration

`CameraConfig` combines:

- source URI,
- detector config,
- tracker config,
- calibration,
- lane definitions,
- conflict zones,
- signal timing config,
- privacy policy.

This means a camera is not just a video address. It is an operational contract.

### 6.5 Traffic outputs

The repository defines model types for:

- lane metrics,
- traffic metrics,
- alerts,
- congestion forecasts,
- control recommendations,
- drift reports,
- review items,
- audit records.

Those types are used consistently in persistence, events, and the API.

## 7. Ingestion Layer

The ingestion layer lives in `src/urbanflow/ingestion/`.

### 7.1 Source selection

`src/urbanflow/ingestion/factory.py` picks the source backend from the camera’s `source_uri`.

If the URI starts with `synthetic://`, the system creates a `SyntheticIntersectionSource`.

Otherwise, it uses `OpenCVSource`.

This is a clean split:

- synthetic demo for deterministic smoke tests,
- OpenCV for file or RTSP sources.

### 7.2 Synthetic source

`src/urbanflow/ingestion/synthetic.py` is a major part of the repository.

It generates a deterministic traffic scene with:

- lanes and flow direction,
- vehicle spawns,
- signal phases,
- queues,
- a stalled truck,
- a wrong-way vehicle,
- crossing pedestrians.

This source emits `FramePacket` objects with hidden truth data stored in metadata.

Important consequence:

- the synthetic pipeline can exercise the full stack without model downloads,
- but it is not a real-world accuracy benchmark.

The synthetic source is used to validate:

- tracker identity continuity,
- lane assignment,
- queue growth and release,
- incidents,
- redaction,
- forecasting,
- control advisories,
- event publishing,
- persistence,
- dashboard refresh.

### 7.3 OpenCV source

`src/urbanflow/ingestion/opencv_source.py` handles:

- file input,
- digitized camera input,
- RTSP reconnect logic,
- file looping,
- bounded backoff.

This source is the portable real-video path.

Its behavior is defensive:

- it retries when the source cannot open,
- it backs off exponentially,
- it loops local files if configured,
- it tears down and reopens on RTSP failure.

### 7.4 Frame packet contract

The ingestion layer emits `FramePacket` objects from `src/urbanflow/domain/frame.py`.

Those packets carry:

- `camera_id`,
- `frame_index`,
- `captured_at`,
- `image`,
- optional source timestamp,
- metadata.

The metadata is where synthetic truth, signal phase, and other source-specific fields can live.

## 8. Detection Layer

The detection layer is in `src/urbanflow/vision/detector.py`.

### 8.1 Detector abstraction

The repository defines an abstract `Detector` interface with one async method:

- `detect(frame) -> list[Detection]`

That gives the rest of the pipeline a stable contract.

### 8.2 Synthetic truth detector

`SyntheticTruthDetector` reads `truth_detections` from frame metadata and applies:

- miss rate,
- position noise,
- confidence sampling.

This is a deliberately perturbed wrapper around known synthetic truth.

It exists to simulate detection imperfections without needing a real model.

### 8.3 Ultralytics detector

`UltralyticsDetector` loads a YOLO-style checkpoint via `YOLO(config.model)`.

The config default is `yolo11n.pt`.

That means:

- the repository expects a pretrained checkpoint path,
- it does not train that detector in-repo,
- and it does not show a checked-in fine-tuned real-data detector training pipeline.

The detector wrapper converts the model’s outputs into UrbanFlow `Detection` objects.

### 8.4 ONNX YOLO detector

`OnnxYoloDetector` is an inference adapter for common YOLO exports.

It handles:

- letterboxing,
- inference session creation,
- postprocessing,
- NMS,
- coordinate unpadding and scaling.

This is not training code. It is deployment/inference glue.

### 8.5 Detector selection

`create_detector()` chooses among:

- `synthetic`,
- `ultralytics` / `yolo`,
- `onnx` / `onnxruntime`.

So the same downstream pipeline can run on synthetic detections, pretrained YOLO, or exported ONNX models.

## 9. Tracking Layer

The tracker implementation is in `src/urbanflow/vision/tracker.py`.

### 9.1 Tracker abstraction

The `MultiObjectTracker` interface turns frame detections into temporal track identities.

That identity is critical because the analytics engine computes trajectory-based and lane-transition-based logic.

### 9.2 IoU tracker

`IoUTracker` is the deterministic fallback.

It:

- matches detections to existing tracks by label and IoU,
- creates tracks for unmatched detections,
- ages out stale tracks,
- emits `TrackedObject` outputs once a minimum hit count is satisfied.

This is a simple stateful matcher, not a learning-based tracker.

It is suitable for smoke tests and CPU demos.

### 9.3 BoxMOT adapter

`BoxMOTTracker` wraps BoxMOT trackers such as:

- ByteTrack,
- BoT-SORT,
- DeepOCSORT,
- OCSORT,
- StrongSORT.

This path converts UrbanFlow detections into the expected tracker tensor format, then converts tracker outputs back into UrbanFlow track models.

### 9.4 Track identity semantics

The tracker outputs are the bridge between detection and analytics.

That means they influence:

- speed estimation,
- queue clustering,
- stopped-vehicle logic,
- wrong-way logic,
- review item generation,
- ReID matching,
- event publication,
- persistence,
- frontend display.

## 10. Calibration and Road-Plane Geometry

The calibration logic is in `src/urbanflow/vision/calibration.py`, and it is consumed by the analytics engine.

When a camera has calibration data, the system can map image coordinates into world coordinates.

That supports:

- road-plane speed estimation,
- more meaningful motion analysis,
- better lane assignment,
- queue and trajectory reasoning.

The calibration workflow is exposed through the CLI `calibrate` command.

The repository also contains `data/calibration/demo_correspondences.csv` and a rendered calibration artifact in `artifacts/calibration.yaml`.

Important limitation:

- calibration quality in the repo is demonstrated,
- but operational accuracy depends on real survey-grade correspondences.

## 11. Analytics Engine

The main analytics loop lives in `src/urbanflow/analytics/engine.py`.

This is the point where raw detections become traffic semantics.

### 11.1 Responsibilities

The engine:

- assigns lanes to tracks,
- computes world positions if calibration exists,
- updates trajectory history,
- estimates velocity and speed,
- detects stopped tracks,
- derives turning movements from lane transitions,
- estimates queues,
- detects incidents,
- aggregates traffic metrics,
- checks drift at intervals.

### 11.2 Lane assignment

`LaneMap` maps image positions to lane IDs.

The engine preserves the previous lane where possible so lane assignment is stable and not overly noisy.

If a track accumulates multiple lane IDs over time, the trajectory store can attach:

- `lane_sequence`,
- a derived turning movement like `northbound_1->westbound_1`.

### 11.3 World projection

If the camera has a homography, image positions are projected into world space.

That output is then used by the trajectory store to estimate motion.

### 11.4 Trajectory state

`TrajectoryStore` retains:

- positions over time,
- lane history,
- velocity estimates,
- dwell times.

This state is camera-local and temporal.

That is why the architecture scales by camera rather than by arbitrary frame sharding.

### 11.5 Queue estimation

`QueueEstimator` produces per-lane queue statistics.

Those queue stats flow into:

- traffic metrics,
- signal control recommendation,
- forecasting features.

### 11.6 Incident detection

`IncidentDetector` is responsible for operational alerts such as:

- stopped vehicle,
- wrong-way movement,
- pedestrian conflict,
- camera quality degradation.

The implementation reflects the repository’s stated focus on meaningful operational events rather than raw detection scores alone.

### 11.7 Traffic aggregation

`TrafficAggregator` condenses the per-frame state into periodic metrics:

- active tracks,
- total interval count,
- average speed,
- maximum queue length,
- processing latency,
- processing FPS.

This is the primary metric object the UI and API consume.

### 11.8 Drift monitoring

`DriftMonitor` periodically inspects the frame and detections to decide whether quality has degraded.

That report can be persisted and published like any other event.

## 12. Forecasting

The repository contains two forecasting approaches.

### 12.1 Online baseline

`src/urbanflow/forecasting/baseline.py` implements `OnlineCongestionForecaster`.

It is an EWMA-plus-trend baseline used online in the pipeline.

For each new metric, it estimates 5, 10, and 15 minute congestion forecasts from:

- recent volume,
- queue level,
- simple trend estimates.

This baseline is explicitly labeled as a replacement target rather than a final operational model.

### 12.2 Ridge autoregression

`src/urbanflow/forecasting/ridge.py` implements a transparent ridge autoregressive model.

It is trained from CSV data and produces:

- saved model JSON,
- evaluation JSON,
- MAE by horizon.

This is a real training path, but it is classical regression, not a deep pretrained network.

It is more interpretable than a black-box deep model and fits the project’s emphasis on explainability.

### 12.3 Forecasting role in the system

Forecasts are:

- generated from the streaming metric path,
- persisted,
- published on the event bus,
- displayed in the dashboard.

That means the forecasts are operational outputs, not just offline scripts.

## 13. Signal Control

The control subsystem lives in `src/urbanflow/control/`.

### 13.1 Advisory-only principle

The repository is very explicit that control output is simulation-only.

That is not a cosmetic label. The code and docs reinforce the boundary:

- no field controller integration,
- no live actuation,
- no direct traffic-light command path.

### 13.2 Max-pressure controller

`MaxPressureController` computes queue pressure per phase and recommends a phase and green duration with safeguards.

It uses:

- minimum green,
- maximum green,
- hysteresis,
- pressure comparison among phases.

It returns a `ControlRecommendation` object containing:

- current phase,
- recommended phase,
- recommended green duration,
- phase pressures,
- reason,
- safeguard metadata.

### 13.3 Simulation comparison

`src/urbanflow/control/simulator.py` compares fixed timing against max-pressure across multiple seeds.

It outputs:

- total delay,
- mean queue,
- max queue,
- throughput,
- switch count,
- bootstrap confidence intervals.

This is useful as a research scaffold, not as proof of field effectiveness.

## 14. Privacy and Security

Privacy protection is one of the stronger themes in the repository.

### 14.1 Redaction

`src/urbanflow/privacy/redaction.py` blurs person and plate regions in outgoing images.

The pipeline applies redaction before writing snapshots and before exposing operator views.

### 14.2 ANPR

`src/urbanflow/privacy/anpr.py` contains an opt-in OCR/tokenization path.

Important details:

- ANPR is disabled by default,
- the service returns HMAC tokens, not raw plate text,
- enforcement mode must be explicitly enabled,
- the code treats this as a separate policy boundary.

This is a good example of privacy by default.

### 14.3 Repository masking

The persistence layer masks credentials in source URIs before storing or exposing them.

That matters because camera URIs often contain embedded credentials.

### 14.4 Audit records

Review updates, alert status changes, and some privacy-sensitive operations write audit records.

That provides a trace of who changed what and when.

### 14.5 Security posture

The docs recommend:

- OIDC and RBAC for production,
- encrypted streams where possible,
- secret management,
- authenticated edge events,
- encrypted storage,
- short retention,
- no personal data in logs,
- independent safety review before any actuation.

## 15. Persistence

Persistence is abstracted through `src/urbanflow/persistence/`.

### 15.1 Storage factory

`create_storage()` returns either:

- `MemoryRepository` for the zero-dependency profile,
- or `UrbanFlowRepository` backed by a database.

### 15.2 Memory repository

`MemoryRepository` is the lightweight demo store.

It keeps:

- cameras,
- metrics,
- alerts,
- controls,
- forecasts,
- drift reports,
- review items,
- audits.

This is enough for a fully working demo stack without SQLite or Postgres.

### 15.3 Database repository

`UrbanFlowRepository` persists the same entities through SQLAlchemy models.

It supports:

- camera upserts,
- camera last-seen updates,
- metric writes,
- alert writes and status updates,
- control writes,
- forecast writes,
- drift writes,
- review writes and status updates,
- audit writes,
- query endpoints for latest/current/history lists.

### 15.4 Database backend selection

The system distinguishes:

- `memory://` for in-process operation,
- SQLite for durable local use,
- PostgreSQL/TimescaleDB for richer deployment.

The factory reports the backend type to the readiness endpoint.

## 16. Event System

The event system is in `src/urbanflow/events/`.

### 16.1 Envelope

Every event uses a versioned envelope with:

- schema version,
- event ID,
- event type,
- camera ID,
- timestamp,
- payload,
- trace ID.

This is a strong contract choice because it lets the system evolve without mixing transport details into business objects.

### 16.2 Event types

The repository defines event types for:

- tracks,
- traffic metrics,
- alerts,
- control recommendations,
- congestion forecasts,
- drift reports,
- review items,
- camera status.

### 16.3 Memory bus

The memory bus is process-local pub/sub.

It is useful for demos and tests, but it only lasts for the process lifetime.

### 16.4 Kafka bus

The Kafka bus publishes the same envelopes to versioned topics.

It supports:

- durable transport,
- consumer replay,
- topic-based routing.

That lets the project separate application semantics from transport implementation.

## 17. Pipeline Runner

The most important orchestration code is in `src/urbanflow/pipeline/runner.py`.

This file is where the runtime actually ties together everything else.

### 17.1 Initialization

`PipelineRunner` receives:

- settings,
- camera config,
- source,
- detector,
- tracker,
- event bus,
- repository,
- optional ReID matcher,
- optional ANPR service,
- optional output video path.

It also initializes:

- analytics engine,
- redactor,
- review service,
- online forecaster,
- optional controller,
- latency recorder,
- rolling FPS history,
- plate-token cache.

### 17.2 Run loop

`run()` does the following:

- marks the camera as starting,
- publishes a camera status event,
- iterates frames from the source,
- processes each frame,
- stops after a frame limit if requested,
- on failure publishes a failed status,
- on shutdown publishes stopped status.

### 17.3 Frame processing sequence

For each frame:

1. record start time,
2. run detection,
3. run tracking,
4. annotate plate tokens if ANPR is enabled,
5. compute processing FPS and partial latency,
6. pass results into analytics,
7. optionally assign global IDs via ReID,
8. record latency metrics,
9. update Prometheus metrics,
10. render overlays,
11. redact sensitive regions,
12. write snapshot,
13. optionally append to output video,
14. persist and publish outputs.

That sequence is the live heart of the application.

### 17.4 Publishing cadence

The runner throttles some outputs:

- track publishing is periodic,
- camera-seen updates happen periodically,
- snapshots are sampled at configured intervals,
- control recommendations are issued on the signal decision interval.

This avoids overwhelming storage and transport.

### 17.5 Review generation

The review service creates items from:

- low-confidence detections,
- low-confidence alerts.

That means uncertain situations are routed for human review rather than silently ignored.

### 17.6 Output redaction

The redactor blurs person and license-plate regions in outgoing images.

The runner writes redacted snapshots, not raw images, by default.

## 18. DeepStream and Edge Path

The repository includes a bridge in `src/urbanflow/edge/deepstream_bridge.py` and DeepStream config templates under `configs/deepstream/`.

The architecture docs describe this as an edge-oriented path where:

- DeepStream handles decode, batching, inference, and tracking,
- metadata is published to Kafka,
- UrbanFlow consumes the metadata contract.

The project intentionally avoids relying on deprecated DeepStream Python bindings in its core application.

This matters because the portable app should not be tightly coupled to a fragile or outdated edge SDK interface.

## 19. FastAPI App

`src/urbanflow/api/app.py` binds the runtime to HTTP and WebSocket endpoints.

### 19.1 Lifespan behavior

On startup, the API:

- initializes storage,
- upserts cameras,
- starts the event bus,
- creates runtime state,
- starts event relay,
- optionally starts demo pipelines inside the API process.

On shutdown, it:

- cancels the pipeline task,
- closes the supervisor,
- cancels the relay task,
- closes the event bus,
- closes storage.

### 19.2 HTTP endpoints

Major endpoints:

- `GET /` — service metadata,
- `GET /health/live` — liveness,
- `GET /health/ready` — readiness,
- `GET /metrics` — Prometheus text exposition,
- `GET /api/v1/cameras` — camera list,
- `GET /api/v1/cameras/{camera_id}/snapshot` — latest redacted snapshot,
- `GET /api/v1/metrics/latest` — latest traffic metric,
- `GET /api/v1/metrics/history` — historical metrics,
- `GET /api/v1/alerts` — alerts,
- `PATCH /api/v1/alerts/{alert_id}` — alert status updates,
- `GET /api/v1/control/latest` — latest control recommendation,
- `GET /api/v1/forecasts/latest` — latest congestion forecast,
- `GET /api/v1/review/items` — review queue,
- `PATCH /api/v1/review/items/{review_id}` — review status updates,
- `POST /api/v1/review/export` — export selected review items to CVAT ZIP.

### 19.3 API security

Write endpoints require the API key dependency.

This is not the same as a full enterprise authorization model, but it is a deliberate guardrail.

### 19.4 WebSocket feed

`/ws/live` emits a snapshot of the latest known events and then keeps the connection open for live updates.

The browser uses this channel to update the dashboard without polling for every change.

## 20. Frontend Dashboard

The frontend lives in `web/src/`.

### 20.1 App composition

`App.tsx` manages:

- camera list,
- selected camera,
- current traffic metric,
- metric history,
- alerts,
- forecast,
- control recommendation,
- error state,
- live event handling.

The component fetches an initial snapshot from the API and then listens to the live WebSocket feed.

### 20.2 Camera panel

`CameraPanel.tsx` shows:

- camera name,
- camera status,
- privacy-redacted live snapshot,
- active track count,
- processing FPS,
- privacy note.

### 20.3 KPI cards

`KpiCard.tsx` renders the top-level summary indicators:

- active tracks,
- average speed,
- max queue,
- occupancy,
- per-frame latency,
- critical incidents.

### 20.4 Camera map

`CameraMap.tsx` uses MapLibre to plot cameras with latitude and longitude.

Markers are clickable and change the selected camera.

### 20.5 Traffic chart

`TrafficChart.tsx` renders a Recharts area chart for:

- volume,
- maximum queue length.

It shows the last 60 minutes of history.

### 20.6 Incident feed

`AlertFeed.tsx` lists alerts with severity styling, timestamps, titles, descriptions, and lane context.

### 20.7 Signal panel

`SignalPanel.tsx` shows:

- recommended phase,
- recommended green duration,
- the reason,
- forecast strip for 5/10/15 minute horizons.

It is explicitly labeled “simulation only.”

### 20.8 Live hook

`useLiveFeed.ts` manages:

- socket connection,
- reconnect logic,
- ping messages,
- snapshot handling,
- event dispatch to the app state.

This is what turns the dashboard into a live operations view.

### 20.9 Visual design

The styling in `web/src/styles.css` uses:

- dark atmospheric gradients,
- glassy panels,
- strong typography,
- compact KPI tiles,
- responsive layout rules.

The design is not minimal boilerplate. It is intentionally branded and operational.

## 21. Review Workflow

The review subsystem sits between low-confidence outputs and human correction.

### 21.1 Low-confidence items

The review service creates review items when:

- detections are below a configured confidence threshold,
- alerts are below a confidence threshold.

### 21.2 Review artifacts

Each review item can write a frame image into `artifacts/review/`.

This gives operators something concrete to inspect.

### 21.3 Export

The API can export review items as a CVAT image-task archive.

That supports data curation and annotation workflows outside the live system.

## 22. Observability

Observability is handled in several layers.

### 22.1 Metrics

The Prometheus metrics layer records:

- total frames,
- processing latency,
- active tracks,
- processing FPS,
- detections by label,
- queue lengths by lane,
- alert counts by type and severity,
- event publish failures,
- camera quality degradation.

### 22.2 Tracing

OpenTelemetry integration is available through settings.

### 22.3 Latency recording

The pipeline includes a `LatencyRecorder` to measure performance distributions.

### 22.4 Reports

Validation and benchmark outputs are stored under `artifacts/reports/`.

That makes the repository more inspectable than a codebase that only logs to stdout.

## 23. Evaluation and Benchmarking

The `evaluation/` and `scripts/` directories support benchmarking and reporting.

Examples include:

- pipeline throughput benchmarking,
- inference benchmarking,
- control simulation evaluation,
- operational reporting,
- MLflow logging of completed reports.

The validation report documents:

- test coverage,
- synthetic pipeline performance,
- forecast evaluation,
- control simulation results,
- calibration demo,
- and limitations of the current evidence.

This is a serious signal that the repository is intended as an evidence-driven portfolio project, not just a demo app.

## 24. Tests

The `tests/` tree includes unit and integration tests for:

- tracker behavior,
- calibration,
- settings,
- repository and forecasting round trips,
- privacy review,
- aggregation semantics,
- queue control,
- evaluation paths,
- API behavior,
- synthetic pipeline,
- synthetic source,
- DeepStream bridge parsing,
- CLI/reporting,
- MLflow logging.

This matters because many systems like this look coherent until the first round of tests forces the implicit assumptions into the open.

## 25. Deployment Assets

The repository contains deployment scaffolding for:

- Docker Compose,
- Dockerfiles,
- Nginx,
- Helm,
- Prometheus,
- Grafana,
- DeepStream templates.

The README also documents service URLs for a platform stack including:

- frontend dashboard,
- FastAPI,
- Prometheus,
- Grafana,
- Redpanda/Kafka,
- TimescaleDB.

That means the codebase is designed for both local demo and multi-service deployment.

## 26. What Happens in the Default Demo

If you run the default synthetic profile, the sequence is roughly:

1. the camera config is loaded,
2. `SyntheticIntersectionSource` emits a frame plus hidden truth detections,
3. `SyntheticTruthDetector` perturbs that truth,
4. `IoUTracker` assigns local track IDs,
5. `AnalyticsEngine` maps objects to lanes and estimates motion,
6. queue and incident logic run,
7. the online forecaster updates,
8. the max-pressure controller may emit a recommendation if signal config exists,
9. the redactor blurs sensitive regions,
10. snapshot/video artifacts are written,
11. events are published,
12. the repository persists outputs,
13. the API relays the latest events,
14. the dashboard updates live.

That is the main vertical slice the repository demonstrates.

## 27. What Happens in a Real-Video Path

If you switch to a real file or RTSP camera:

1. OpenCV reads frames and reconnects if needed,
2. a YOLO/ONNX detector produces detections,
3. a tracker like ByteTrack or BoT-SORT associates objects,
4. the same analytics engine computes traffic semantics,
5. the same persistence, events, API, and dashboard layers continue to work.

This is a good sign architecturally: the lower layers can be swapped without rewriting the upper stack.

## 28. What Happens at the Edge

The edge path is conceptually different:

1. DeepStream does the video decode and GPU inference work,
2. metadata is serialized and sent through Kafka or another broker,
3. UrbanFlow consumes a compact event contract,
4. analytics and downstream layers can remain portable.

This allows the repository to sketch an NVIDIA edge deployment without forcing the whole backend to depend on a deprecated or hardware-specific Python interface.

## 29. Strong Points

The repository’s strongest traits are:

- clear separation of concerns,
- explicit safety boundary around signal control,
- usable synthetic demo mode,
- unified event contract,
- good privacy defaults,
- working frontend and backend split,
- useful evaluation artifacts,
- modular detector/tracker/adaptor interfaces,
- ability to run both purely local and platform-style deployments.

## 30. Weak Points and Gaps

The main gaps are just as important.

### 30.1 No checked-in real-data detector training pipeline

The docs explicitly say detector fine-tuning is a future milestone.

So the repo does not currently present evidence of a real traffic detector trained inside this project.

### 30.2 Some performance claims are synthetic

The validation report makes clear that the synthetic path is for regression and overhead checks, not real traffic accuracy.

### 30.3 Control is not field-ready

The control logic is simulation-only and advisory.

That is the correct safety posture, but it means the repo is not a live traffic signal controller.

### 30.4 DeepStream path is scaffolded

The repository has edge templates and a bridge, but not evidence of a complete hardware-validated DeepStream production path in this workspace.

### 30.5 Forecasting is still baseline-level

The forecast pipeline is honest and interpretable, but it is not a sophisticated production sequence model.

## 31. File-by-File Walkthrough

This section compresses the core files into a reference map.

### 31.1 Project metadata

- [`pyproject.toml`](../pyproject.toml) — package metadata, dependencies, CLI entry point, tool configs.
- [`README.md`](../README.md) — product overview, quickstart, commands, deployment summary.
- [`Dockerfile`](../Dockerfile) — container build for the backend.
- [`docker-compose.yml`](../docker-compose.yml) — multi-service local stack.

### 31.2 Core backend

- [`src/urbanflow/cli.py`](../src/urbanflow/cli.py) — command-line control plane.
- [`src/urbanflow/api/app.py`](../src/urbanflow/api/app.py) — FastAPI application and routes.
- [`src/urbanflow/settings.py`](../src/urbanflow/settings.py) — runtime settings and config loading.
- [`src/urbanflow/pipeline/runner.py`](../src/urbanflow/pipeline/runner.py) — per-camera processing loop.
- [`src/urbanflow/analytics/engine.py`](../src/urbanflow/analytics/engine.py) — high-level analytics orchestrator.
- [`src/urbanflow/forecasting/baseline.py`](../src/urbanflow/forecasting/baseline.py) — online EWMA-trend congestion baseline.
- [`src/urbanflow/forecasting/ridge.py`](../src/urbanflow/forecasting/ridge.py) — trained ridge autoregressive baseline.
- [`src/urbanflow/control/max_pressure.py`](../src/urbanflow/control/max_pressure.py) — queue-pressure advisory controller.
- [`src/urbanflow/control/simulator.py`](../src/urbanflow/control/simulator.py) — fixed-vs-adaptive simulation.

### 31.3 Vision and analytics

- [`src/urbanflow/vision/detector.py`](../src/urbanflow/vision/detector.py) — synthetic, YOLO, and ONNX detector adapters.
- [`src/urbanflow/vision/tracker.py`](../src/urbanflow/vision/tracker.py) — IoU tracker and BoxMOT wrapper.
- [`src/urbanflow/vision/calibration.py`](../src/urbanflow/vision/calibration.py) — homography utilities.
- [`src/urbanflow/vision/rendering.py`](../src/urbanflow/vision/rendering.py) — overlays and visual annotations.
- [`src/urbanflow/vision/reid.py`](../src/urbanflow/vision/reid.py) — cross-camera identity matching.
- [`src/urbanflow/analytics/lanes.py`](../src/urbanflow/analytics/lanes.py) — lane assignment.
- [`src/urbanflow/analytics/queue.py`](../src/urbanflow/analytics/queue.py) — queue statistics.
- [`src/urbanflow/analytics/incidents.py`](../src/urbanflow/analytics/incidents.py) — incident rules.
- [`src/urbanflow/analytics/trajectories.py`](../src/urbanflow/analytics/trajectories.py) — track history and motion estimates.
- [`src/urbanflow/analytics/drift.py`](../src/urbanflow/analytics/drift.py) — quality drift logic.
- [`src/urbanflow/analytics/aggregation.py`](../src/urbanflow/analytics/aggregation.py) — metric aggregation.

### 31.4 I/O and contracts

- [`src/urbanflow/ingestion/factory.py`](../src/urbanflow/ingestion/factory.py) — selects source backend.
- [`src/urbanflow/ingestion/synthetic.py`](../src/urbanflow/ingestion/synthetic.py) — deterministic synthetic scene.
- [`src/urbanflow/ingestion/opencv_source.py`](../src/urbanflow/ingestion/opencv_source.py) — file/RTSP source.
- [`src/urbanflow/events/bus.py`](../src/urbanflow/events/bus.py) — memory/Kafka event bus.
- [`src/urbanflow/events/schemas.py`](../src/urbanflow/events/schemas.py) — event envelope and topic map.
- [`src/urbanflow/persistence/factory.py`](../src/urbanflow/persistence/factory.py) — selects storage backend.
- [`src/urbanflow/persistence/memory.py`](../src/urbanflow/persistence/memory.py) — in-memory store.
- [`src/urbanflow/persistence/repository.py`](../src/urbanflow/persistence/repository.py) — SQL repository.
- [`src/urbanflow/privacy/redaction.py`](../src/urbanflow/privacy/redaction.py) — frame blurring.
- [`src/urbanflow/privacy/anpr.py`](../src/urbanflow/privacy/anpr.py) — optional plate tokenization.
- [`src/urbanflow/review/service.py`](../src/urbanflow/review/service.py) — low-confidence review generation.
- [`src/urbanflow/review/cvat.py`](../src/urbanflow/review/cvat.py) — CVAT export.

### 31.5 Frontend

- [`web/src/App.tsx`](../web/src/App.tsx) — dashboard composition and state management.
- [`web/src/api.ts`](../web/src/api.ts) — HTTP client.
- [`web/src/hooks/useLiveFeed.ts`](../web/src/hooks/useLiveFeed.ts) — WebSocket feed.
- [`web/src/components/CameraPanel.tsx`](../web/src/components/CameraPanel.tsx) — live snapshot and status.
- [`web/src/components/CameraMap.tsx`](../web/src/components/CameraMap.tsx) — MapLibre camera plot.
- [`web/src/components/TrafficChart.tsx`](../web/src/components/TrafficChart.tsx) — trend chart.
- [`web/src/components/AlertFeed.tsx`](../web/src/components/AlertFeed.tsx) — incident list.
- [`web/src/components/SignalPanel.tsx`](../web/src/components/SignalPanel.tsx) — forecast and advisory panel.
- [`web/src/components/KpiCard.tsx`](../web/src/components/KpiCard.tsx) — KPI tile.
- [`web/src/styles.css`](../web/src/styles.css) — visual design system.

## 32. Behavioral Summary by Layer

Here is the shortest accurate explanation of how the system behaves.

| Layer | What it does | Key files |
|---|---|---|
| Source | Produces frames from synthetic scene or OpenCV input | `ingestion/*` |
| Detector | Converts frames to detections | `vision/detector.py` |
| Tracker | Creates temporal identities | `vision/tracker.py` |
| Analytics | Maps tracks to lanes, speeds, queues, incidents | `analytics/*` |
| Forecasting | Predicts congestion over time | `forecasting/*` |
| Control | Generates advisory phase recommendations | `control/*` |
| Privacy | Redacts sensitive regions and tokenizes plate text | `privacy/*` |
| Persistence | Stores outputs in memory or DB | `persistence/*` |
| Events | Publishes versioned messages | `events/*` |
| API | Serves HTTP and WebSocket consumers | `api/app.py` |
| UI | Visualizes live operations | `web/src/*` |

## 33. What Is Real ML Here

This repository contains a mix of learned and non-learned components.

### 33.1 Learned or model-backed

- YOLO-style detector adapter when you provide pretrained or custom weights,
- ONNX detector adapter,
- BoxMOT tracker wrapper with ReID-capable options,
- optional Tesseract-based OCR for plate text recognition,
- ridge autoregressive forecasting trained from CSV.

### 33.2 Not learned in the repo

- synthetic truth generator,
- IoU tracker,
- queue estimation,
- lane assignment,
- incident rules,
- max-pressure advisory control,
- simulation benchmark.

This distinction matters because “AI project” often gets used too loosely. This codebase has real ML integration points, but much of the operational value comes from systems engineering and explicit domain logic.

## 34. What Is Missing for a Real-World Claims Package

If the goal were to claim field-quality traffic perception, the repository would still need:

- real dataset card,
- explicit train/validation/test splits,
- held-out detector metrics,
- real tracker comparison on frozen detections,
- camera-specific calibration accuracy evidence,
- speed and queue error on independently labeled clips,
- incident precision/recall with timing error,
- hardware-specific performance on target deployment hardware,
- audit and privacy validation,
- safety case for any actuation boundary.

The docs themselves acknowledge many of these are future milestones.

## 35. Conclusion

UrbanFlow AI is a well-structured, end-to-end traffic-intelligence platform scaffold with a working synthetic demonstration mode, real API and dashboard wiring, and enough modularity to swap in more realistic perception and deployment components.

Its strongest engineering qualities are:

- clean separation of subsystems,
- explicit use of shared domain contracts,
- useful demo and testing scaffolding,
- strong privacy defaults,
- transparent baseline forecasting,
- advisory-only control,
- and a dashboard that actually reflects live state.

Its most important limitation is also clear:

- the repository does not yet show a completed real-data detector fine-tuning program or field-validated controller,
- so the best description is “platform and research scaffold with a working synthetic demo and model integration points,” not “fully production-proven traffic AI.”

That is the honest technical reading of the project as it stands.
