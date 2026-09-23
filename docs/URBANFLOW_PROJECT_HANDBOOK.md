# UrbanFlow AI — Complete Project Handbook

## How to use this handbook

This guide explains the UrbanFlow AI repository from beginner level to interview level. It is written from the source code, configuration, tests, and project documentation. Read it once from start to finish to understand the system, then use the revision sheet and interview questions before a presentation.

UrbanFlow is a traffic-intelligence platform. It receives camera frames, detects road users, tracks them over time, converts image observations into traffic measurements, detects incidents, forecasts congestion, and produces a signal-control recommendation for simulation. It is a portfolio and research platform: its signal output is advisory and simulation-only. It does not operate a real traffic controller or an enforcement database.

## 1. The problem and the project answer

Traffic cameras produce video, but video by itself is difficult for an operator to use. A useful system must answer operational questions: How many vehicles are present? Which lane is queuing? How fast are vehicles moving? Is a vehicle stopped or travelling in the wrong direction? Is the camera degraded? What might the queue look like in five, ten, or fifteen minutes? Would changing the next signal phase reduce pressure in a simulation?

UrbanFlow turns the video stream into structured, time-stamped information. The central idea is separation. Perception finds objects; tracking gives objects identities; analytics gives those identities meaning in road space; forecasting and control consume the resulting measurements. Because each stage communicates through common models, a synthetic camera, a video file, an RTSP stream, an Ultralytics model, an ONNX model, or a DeepStream edge adapter can use the same downstream analytics.

The default profile is deliberately easy to run: a deterministic synthetic intersection, an in-memory repository, an in-memory event bus, no model download, and no GPU. Optional profiles add real video, YOLO/Ultralytics, ONNX Runtime, BoxMOT, Kafka or Redpanda, SQLite or TimescaleDB, NVIDIA DeepStream, SUMO, MLflow, and OpenTelemetry.

## 2. What happens end to end

The complete path is:

```mermaid
flowchart LR
 A[synthetic / file / RTSP frames] --> B[detector]
 B --> C[tracker identities]
 C --> D[calibration + lane analytics]
 D --> E[metrics, queues, incidents]
 E --> F[forecast + advisory control]
 E --> G[event bus + repository]
 G --> H[FastAPI + WebSocket]
 H --> I[React / MapLibre dashboard]
```

1. A source emits a `FramePacket` containing camera ID, frame number, capture time, image, and metadata.
2. A detector returns bounding boxes, classes, confidence, and optional embeddings. The synthetic detector can produce hidden ground truth with controlled misses and noise; the real profiles wrap Ultralytics or ONNX YOLO.
3. A tracker associates detections between frames. The portable baseline uses IoU matching; optional BoxMOT adapters provide ByteTrack, BoT-SORT, DeepOCSORT, or another configured tracker.
4. Calibration projects image points onto a road plane. Lane polygons and stop lines turn geometry into road semantics.
5. `AnalyticsEngine` assigns lanes, estimates speed and trajectories, counts vehicles, measures occupancy and queue length, calculates dwell and turning transitions, and creates incidents.
6. The pipeline redacts configured people and plates, writes a snapshot, optionally writes an output video, and stores/publishes metrics, forecasts, alerts, drift reports, control recommendations, and review items.
7. The event bus is memory-only in the demo or Kafka-compatible in the platform profile. The repository is memory-only, SQLite, or PostgreSQL/TimescaleDB.
8. FastAPI reads current and historical state and relays live event envelopes through WebSocket. React displays the operator view. Prometheus reads `/metrics`; Grafana provides dashboards.

## 3. Repository map

| Area | Purpose |
|---|---|
| `src/urbanflow/domain` | Shared geometry, camera, detection, track, metric, alert, and control models |
| `src/urbanflow/ingestion` | Synthetic, file, and reconnecting RTSP frame sources |
| `src/urbanflow/vision` | Detectors, trackers, calibration, rendering, and cross-camera ReID |
| `src/urbanflow/analytics` | Lanes, geometry, queues, trajectories, incidents, aggregation, and drift |
| `src/urbanflow/pipeline` | The per-camera orchestration loop and multi-camera supervisor |
| `src/urbanflow/forecasting` | Online forecast and transparent ridge autoregressive baseline |
| `src/urbanflow/control` | Max-pressure advisory and traffic simulation |
| `src/urbanflow/persistence` | Repository contract, memory backend, SQLAlchemy database backend, and factory |
| `src/urbanflow/events` | Versioned event envelope and memory/Kafka buses |
| `src/urbanflow/api` | FastAPI routes, health checks, auth dependency, and WebSocket relay |
| `src/urbanflow/privacy` | Image redaction, ANPR tokenization, and audit support |
| `src/urbanflow/review` | Low-confidence/incident review items and CVAT export |
| `src/urbanflow/evaluation` | Latency, MOT, operational evaluation, and report generation |
| `src/urbanflow/observability` | Prometheus metrics and OpenTelemetry hooks |
| `src/urbanflow/mlops` | Optional MLflow report logging |
| `src/urbanflow/edge` | DeepStream metadata bridge |
| `web` | React + TypeScript + MapLibre operations dashboard |
| `configs` | Camera, experiment, SUMO, and edge configuration |
| `infra` | Docker, Nginx, Prometheus, Grafana, and Helm assets |
| `tests` | Unit and integration tests for the deterministic core |
| `scripts` | Benchmarking, model export, forecast generation, and evaluation helpers |
| `artifacts` | Snapshots, videos, reports, model metadata, and calibration outputs |

## 4. Configuration and startup

`Settings` in `src/urbanflow/settings.py` uses Pydantic Settings. Environment variables use the `URBANFLOW_` prefix, and nested values use `__`. Defaults select `memory://`, the memory event bus, a synthetic camera YAML, disabled ANPR, disabled ReID, and disabled tracing. This means the first demo does not need PostgreSQL, Kafka, a model registry, or a GPU.

The Python package supports Python 3.11 through 3.13. Core dependencies include FastAPI, Uvicorn, Pydantic, NumPy, OpenCV, SQLAlchemy, Typer, PyYAML, Prometheus Client, and `orjson`. Optional extras separate concerns: `platform` adds database/Kafka drivers, `ml` adds Ultralytics and BoxMOT, `edge` adds ONNX Runtime, `evaluation` adds MOT metrics and scientific tools, `mlops` adds MLflow and tracing, `sumo` adds TraCI, and `dev` adds tests, Ruff, and mypy.

The quickest local path is:

```text
uv sync
uv run urbanflow serve --demo --host 0.0.0.0 --port 8000
open http://localhost:8000/docs
open http://localhost:8000/health/ready
```

The dashboard runs separately with `cd web`, `npm install`, and `npm run dev`. The full Compose profile starts the dashboard on port 3000, API on 8000, Prometheus on 9090, Grafana on 3001, Redpanda on 19092, and TimescaleDB on 5432. Demonstration credentials in Compose must be replaced in a real deployment.

## 5. Ingestion: where frames come from

`SyntheticIntersectionSource` creates repeatable traffic scenes and hidden truth. It is valuable for unit tests, demos, and regression checks because the same configuration can be run repeatedly. It does not prove real-world detector accuracy.

`OpenCVSource` handles a local video or an RTSP URI. It reads frames, attaches timestamps, and has reconnect behavior for a temporary source failure. Configuration chooses FPS hints, looping, and source URI. Secrets belong in runtime configuration or a deployment secret store; they should not be committed to YAML.

The DeepStream path is a deployment boundary. DeepStream handles RTSP decode, batching, TensorRT inference, and GPU tracking. Its metadata is mapped to UrbanFlow's small contract containing camera ID, timestamp, and objects. The core analytics do not depend on deprecated DeepStream Python bindings, so a portable CPU demo and an NVIDIA edge deployment can share the semantic layer.

## 6. Detection and tracking

A detection is a single-frame observation: class, confidence, bounding box, and optional embedding. A track is a temporal identity: track ID, current box, history, velocity-related information, and attributes. Detection answers “what is visible now?” Tracking answers “is this the same object I saw earlier?”

The IoU tracker is a simple baseline. It compares a new box with active boxes, accepts matches above an overlap threshold, creates IDs for unmatched detections, and expires tracks that disappear. It is deterministic and useful for testing analytics. It is not the strongest choice for occlusion or crowded scenes.

The BoxMOT adapter lets experiments compare ByteTrack, BoT-SORT, DeepOCSORT, and other trackers. The comparison script freezes detector outputs first, then gives the identical detection cache to every tracker. That is important: otherwise a tracker comparison can accidentally measure detector differences. Real accuracy claims require annotated data and metrics such as HOTA, MOTA, and IDF1.

## 7. Calibration and road-plane meaning

Pixels are not metres. A car moving ten pixels near the camera may have a different real speed than one moving ten pixels far away. A homography maps image coordinates to a ground-plane coordinate system. The calibration command estimates a 3×3 matrix from measured point correspondences and writes YAML with reprojection error.

For road semantics, the bottom center of a vehicle box is usually a better contact point than the box center. Lane polygons identify the lane; queue zones identify the region used for queue measurement; stop lines and direction vectors support signal and wrong-way logic. A bad calibration produces plausible-looking but incorrect speed and queue numbers, so calibration error belongs in the operational report.

## 8. Analytics: turning tracks into operations

`AnalyticsEngine` is where raw tracks become decisions that an operator understands. It can compute interval counts, speed, occupancy, queue clusters, trajectories, dwell time, and lane transitions. Vehicle classes are separated from people and bicycles so a pedestrian does not inflate a vehicle queue.

Queue length is a semantic estimate, not simply the number of boxes. The engine uses lane membership, road-plane positions, configured queue zones, and cluster rules. Occupancy is the share of a lane or zone occupied during an interval. Dwell time measures how long an object remains in a region. Each metric carries camera and time context so historical queries remain meaningful.

Incident rules include stopped vehicle, wrong-way movement, pedestrian conflict, and camera-quality degradation. The result contains alerts with a type, severity, timestamp, and evidence context. The review service creates an image task for low-confidence detections and suitable alerts, using the already-redacted frame.

## 9. The pipeline runner, frame by frame

`PipelineRunner._process_frame` is the best function to understand for an interview. It calls detector, tracker, optional ANPR tokenization, analytics, optional cross-camera matching, latency recording, Prometheus updates, overlay rendering, redaction, snapshot/video writing, and persistence/event publication.

For each frame, the runner records processing latency and rolling FPS. It increments counters for frames, detections, active tracks, queue length, and alerts. It saves metrics only when an analytics interval produces one, while tracks are published at a controlled cadence. Camera liveness is persisted periodically rather than on every frame. Control recommendations are throttled by the configured signal decision interval.

The runner closes the source and publishes a stopped status even when a pipeline fails. A failed camera publishes a failure event and does not silently mark the camera healthy. The multi-camera supervisor owns independent source, detector, tracker, and trajectory state per camera; one camera's tracking state should not corrupt another camera.

## 10. Forecasting and signal advisory

The online forecaster consumes recent traffic metrics and produces a short horizon such as five, ten, and fifteen minutes. The ridge autoregressive path is a transparent versioned training workflow: generate reproducible data, train on lagged features, evaluate, and save JSON model metadata and metrics. This is easier to explain and audit than an opaque deep sequence model.

`MaxPressureController` estimates pressure from lane queues and configured signal phases. Its output is a recommendation with timing information and a `simulation_only` safety boundary. `control/simulator.py` compares the advisory strategy with a stochastic fixed-time baseline over multiple random seeds. A credible claim uses the distribution and bootstrap interval, not one lucky run. The API and UI deliberately label this output advisory.

## 11. Storage and events

The repository interface lets the application use an in-memory store for a zero-dependency demo, SQLite for durable local work, or PostgreSQL/TimescaleDB for concurrent services and time-series retention. The repository saves cameras, metrics, forecasts, alerts, control recommendations, review items, drift reports, and audit records. Snapshots are disposable derived artifacts; structured records are the source of truth.

The event envelope includes schema version, event ID, event type, camera ID, occurrence time, payload, and optional trace ID. Topic names are versioned, for example `urbanflow.traffic-metrics.v1`. The memory bus is process-lifetime delivery; Kafka provides durable replay, but consumers still need idempotency for exactly-once-like effects. The API subscribes to the bus and broadcasts the event JSON to connected WebSocket clients.

## 12. API and dashboard

FastAPI exposes `/health/live` for process liveness and `/health/ready` for storage readiness, `/metrics` for Prometheus, camera listing and redacted snapshots, latest and historical metrics, alerts, forecasts, control recommendations, review endpoints, and `/ws/live` for live events. Write-style actions use the API-key dependency when configured; a production system should replace a shared key with OIDC, roles, and camera scopes.

The React/TypeScript dashboard is an operator surface, not a model-training interface. It combines KPI cards, camera/map information, a redacted snapshot, charts, incidents, forecasts, and the signal advisory. It receives initial state from REST and updates from WebSocket. MapLibre is useful for geographic context; Grafana is better for long-term operational dashboards.

## 13. Privacy and security

The redactor is applied before snapshots, output video, and review evidence are written. It can blur people and plates according to camera privacy configuration. Optional ANPR is disabled by default. If enabled, the service creates an HMAC-based plate token rather than storing the raw plate in the normal operational record and writes an audit entry for token creation.

RTSP credentials are runtime secrets. CORS, API keys, database passwords, Kafka credentials, and ANPR HMAC keys must be changed for deployment. The repository's safety boundary is deliberate: no direct traffic-controller actuation, no law-enforcement workflow, and no claim that a blurred screenshot proves a detector is accurate.

## 14. Evaluation and quality gates

Tests cover settings, calibration, queue/control behavior, event edges, privacy, aggregation semantics, synthetic ingestion, synthetic pipeline, API behavior, reporting adapters, and evaluation helpers. The project uses Ruff for lint and format, mypy for typing, pytest with coverage, and scripts for benchmark gates.

Operational evaluation should report throughput, p50/p95 latency, dropped/reconnect frames, camera quality, metric freshness, and alert precision/recall. Perception evaluation should report detector precision/recall and tracking HOTA/MOTA/IDF1 on annotated data. Analytics evaluation should compare speed, count, occupancy, queue, and incident results against a labeled reference. Forecasting should use a time-based split and MAE/RMSE by horizon. Control evaluation should use multiple seeds and confidence intervals.

The synthetic path proves wiring and semantics. It does not prove performance in rain, night, occlusion, unusual camera angles, or a new city. That distinction is one of the most important interview answers.

## 15. Docker, Helm, and production shape

Compose packages API, web, Prometheus, Grafana, Redpanda, and TimescaleDB for a local platform demonstration. The Helm chart separates API and worker deployments and includes a PVC and ConfigMap. A production deployment would need stronger identity, secret management, durable object retention, camera partition assignment, database migrations, backups, rate limits, and tested rollback procedures.

Scale by camera partitions, not arbitrary frame fan-out. Tracking and trajectories are sequential per camera, so a stable hash of camera ID should assign a camera to one worker. Reassignment must reset or restore tracker state. Kafka can distribute events, but it does not remove the sequential requirement inside a camera partition.

## 16. A complete demo recipe

1. Run `uv sync` and the synthetic API with `uv run urbanflow serve --demo`.
2. Open `/health/ready` and `/docs` to show readiness and discoverability.
3. Open the React dashboard and identify camera status, snapshot, active tracks, speed, occupancy, queue, and event updates.
4. Show an alert and explain that the evidence is redacted and reviewable.
5. Show a forecast and signal recommendation; point out `simulation_only`.
6. Run the pipeline benchmark and open its JSON report.
7. Show the camera YAML, calibration file, and tracker comparison script.
8. Show Docker Compose, Prometheus, and Grafana to explain the deployment boundary.
9. Finish with the limitation: synthetic functional validation is complete, while real-world accuracy requires annotated public data and hardware-specific measurement.

## 17. Interview questions and strong answers

### What is UrbanFlow AI?

It is a multi-camera traffic-intelligence platform. It transforms video into tracks, road-space metrics, incidents, forecasts, and simulation-only signal recommendations, then exposes them through an API, WebSocket feed, and operations dashboard.

### Why separate detector, tracker, analytics, and control?

Each layer has a different responsibility and evaluation method. This lets me replace YOLO with ONNX or DeepStream, or replace IoU tracking with ByteTrack, without rewriting queue semantics or the API.

### Why have a synthetic source?

It gives deterministic, repeatable tests without model downloads or a GPU. It proves pipeline wiring and semantic behavior; it is explicitly not evidence of real-world accuracy.

### How does a tracker differ from a detector?

A detector finds objects independently in one frame. A tracker associates observations over time and assigns a stable temporary identity, which enables speed, dwell, trajectories, and stopped-vehicle rules.

### Why is calibration needed?

Image pixels do not directly represent metres. A homography maps image positions to a road plane so speed, queue length, lane location, and direction have physical meaning.

### How is a queue calculated?

The engine uses tracked vehicle contact points, lane polygons, road-plane coordinates, queue zones, and clustering rules. It is a configured operational metric rather than a raw count of bounding boxes.

### Is the signal controller real?

No. It is a safeguarded advisory algorithm and simulator. The repository carries a `simulation_only` boundary and does not connect to a field controller.

### How do you make the system privacy-aware?

Redaction happens before snapshots, video, and review artifacts are written. ANPR is off by default; when enabled, HMAC tokens and audit records are used instead of normal raw-plate storage.

### What changes when Kafka replaces the memory bus?

Delivery becomes durable and replayable across processes, but consumers still need idempotency, schema versioning, consumer groups, and camera-partition ownership. Kafka does not make tracking state concurrent by itself.

### What would you improve next?

I would validate on an annotated public dataset, add hardware-specific DeepStream benchmarks, strengthen authentication and tenant scopes, add migrations and backup drills, and test multi-worker camera rebalancing. I would keep the simulation-only boundary until a separate safety and field-integration program exists.

## 18. Revision sheet

| Remember | Meaning |
|---|---|
| FramePacket | One time-stamped image plus camera metadata |
| Detection | Single-frame box, class, and confidence |
| Track | Temporal identity built from detections |
| Homography | Image-to-road-plane mapping |
| AnalyticsEngine | Converts tracks into traffic semantics |
| Repository | Structured durable or in-memory state |
| Event envelope | Versioned message for live consumers |
| Forecast | Short-horizon queue/congestion estimate |
| Max pressure | Advisory pressure-based phase recommendation |
| Redactor | Removes or obscures sensitive visual details |
| Synthetic profile | Repeatable functional demo, not an accuracy benchmark |
| DeepStream profile | Optional NVIDIA edge ingestion/inference boundary |
| Simulation-only | No direct real-world controller actuation |

## 19. Honest project assessment

UrbanFlow is strongest as a well-structured platform demonstration: it shows how computer vision, streaming, analytics, forecasting, control research, privacy, observability, tests, and deployment fit together. Its clean interfaces and deterministic synthetic path make it teachable and interviewable. Its main evidence limit is equally clear: a repository can demonstrate correct wiring and algorithms without proving accuracy on every real camera. The next professional step is measured validation on annotated data and hardware, not adding more decorative features.
