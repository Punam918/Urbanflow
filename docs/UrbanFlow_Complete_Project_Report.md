# UrbanFlow AI — Code Review and Learning Companion

## Reading map and report scope

This report is for someone who wants to understand UrbanFlow from the first camera frame through the dashboard, and explain the implementation in an interview. Read the learning chapters first, use the implementation reference to locate responsibilities, and use the source index to find exact classes and methods. The CiteMind report supplied by the project owner informed the document structure: purpose, architecture, deployment, operations, evidence and appendices. UrbanFlow's implementation is the authority for technical descriptions.

The source review and verification in this edition were performed on 22 September 2026. The existing handbook and its PDF are retained. This is a separate report with an expanded source index, corrections to metric interpretations, worked calculations, and a record of the changes tested during this review. A source hash in the appendix identifies a file's content at generation time; later edits may move the listed line numbers.

A large platform has different kinds of evidence. Passing automated tests demonstrates behavior exercised by those tests. Building the web application demonstrates TypeScript and bundling compatibility. Neither proves real camera accuracy, multi-camera throughput on a GPU, or field-safe traffic control. Those require their own data and evaluation. This report labels those boundaries so you can answer questions precisely.

## Review improvements and verified outcomes

### Backend: equal-distance queue crash

The calibrated queue estimator constructs pairs of projected distance and TrackedObject. Python sorts tuples lexicographically: it compares the distance first, then compares the second element if the distances tie. TrackedObject instances are not ordered. Two vehicles with identical projected distances could therefore raise TypeError and stop that camera's pipeline. Equal distances are plausible with rounding, overlapping detections, or projection onto the same lane axis.

The estimator now sorts explicitly by the numeric distance. Stable sorting preserves input order for equal distances. The regression test creates two calibrated stopped vehicles at the same projected location and verifies both are counted, both IDs remain present, and the queue length equals one configured vehicle length. It tests a concrete failure condition rather than asserting the implementation's syntax.

### UI: camera changes and request failures

Previously, each selected-camera request called its state setter independently. Selecting camera B while camera A was still loading allowed A's delayed responses to populate B's panels. The updated effect collects results and checks whether that selection is still active before updating state. Failed requests now produce an accessible status message instead of clearing the error unconditionally. Partial results can still render while other panels are unavailable.

Camera-status events now update the fleet list even when the event is for an unselected camera. Metrics, forecasts and other camera-specific events still follow the selection. The live hook ignores malformed JSON and checks disposal before handling callbacks or scheduling reconnects. This prevents a socket closed during effect cleanup from scheduling another connection.

This is a focused reliability improvement. It does not implement full runtime validation of every payload, automatic REST refresh after every reconnect, or ordering reconciliation between a delayed initial REST response and a newer live event. Those are useful follow-up improvements rather than features claimed in this edition.

### Verification performed

- Python suite: 39 passed, with three dependency deprecation warnings.
- Web production build: passed, including TypeScript project compilation.
- Web ESLint: passed.
- Queue tie regression: included in the Python test total.
- Production build still reports a large JavaScript bundle; map and chart libraries make code splitting a useful next optimization.
- Real RTSP cameras, GPU adapters, Kafka/TimescaleDB, SUMO and Helm deployment were not exercised in this review.
- Browser interaction automation was not run; the UI changes were checked by compilation, linting and code review.

The command transcript is summarized here rather than borrowing historical metrics from bundled reports. Earlier benchmark artifacts can be useful examples, but their hardware, configuration, input and date must accompany any performance claim.

## Beginner foundations: how to read this code

A frame is one image from a video. A bounding box is four coordinates enclosing an object. A detection adds a class and confidence to a box. A tracker links boxes across time, assigning an identity such as track 17. A trajectory is the sequence of positions for that identity. A metric summarizes those observations over an interval. An event carries a change to other parts of the program. An API returns current or historical records when asked.

The difference between a class and an object matters. PipelineRunner is a class describing camera-processing behavior. A runner instance owns a particular camera's detector, tracker, analytics state and output cadence. Making separate instances avoids mixing track identities between cameras. A repository is an interface for saving and retrieving records; MemoryRepository and the database repository implement that interface with different storage mechanisms.

An async function can pause while waiting for I/O, allowing other work to proceed. Await does not automatically make CPU-intensive inference parallel or move it to a GPU. You must examine the detector adapter and deployment to know where computation runs. Separate camera workers can scale workload, but individual camera frames must keep temporal order for meaningful tracking and speed estimation.

Pydantic models validate structured inputs. TypeScript types help check UI code at build time; casting JSON to a type does not validate its contents at runtime. YAML config separates camera geometry and model choices from Python logic. An environment variable provides deployment-specific settings without editing source.

## A worked frame-to-dashboard example

Imagine camera demo-intersection-01 producing frame 120. The following numbers are illustrative, not measured results. The source packages the image, camera ID and capture timestamp in FramePacket. The detector returns a car box with confidence 0.91. The tracker associates it with track 17 instead of creating a new identity. Analytics uses the box's road contact point to assign a lane and project it into world coordinates.

Suppose calibrated world positions change from (2, 10) metres to (2, 14) metres across one second. The displacement is four metres and raw speed is 4 m/s, or 14.4 km/h. The trajectory store applies temporal reference selection and smoothing, so the displayed speed can differ from this raw estimate. If calibration is absent, the software cannot turn arbitrary pixel motion into trustworthy metres per second.

When enough interval time has elapsed, TrafficAggregator emits a TrafficMetric with camera ID, observation time, counts, lane records, queue estimates and processing statistics. The runner passes the metric to the forecaster, stores records and publishes typed event envelopes. It renders overlays and applies redaction before writing operational snapshots. REST supplies the dashboard's initial data; WebSocket supplies subsequent events. The camera image panel fetches a refreshed JPEG roughly every two seconds. This is snapshot polling, not a continuous WebRTC or MJPEG video stream.

When an incident is emitted, it is a rule-based interpretation of tracks and geometry. A wrong-way alert is not proof of intent or an enforcement decision. The operator should inspect the redacted evidence and camera configuration. Review exports support that human inspection workflow.

## The mathematics used by this implementation

### Bounding-box overlap

Intersection over Union is intersection area divided by union area. If two boxes each have area 100 and overlap by 60, their union is 140 and IoU is about 0.429. The baseline tracker uses overlap to associate detections with tracks. This is inexpensive and easy to explain but can lose identity when objects overlap, disappear or move far between frames. It is not a learned motion or appearance model.

### Homography and physical units

For image coordinate (u, v), multiply H by the column vector (u, v, 1). If the result is (a, b, c), the world point is (a/c, b/c). H is a 3 by 3 matrix estimated from image/world correspondences. At least four paired points are required. The implementation rejects singular matrices when loading configuration and checks for a near-zero homogeneous denominator when projecting points. Calibration assumes a plane; hills and elevated structures can violate that assumption.

### Speed smoothing

TrajectoryStore estimates velocity using a historical sample between approximately 0.35 and 2 seconds old. It computes Euclidean speed from displacement divided by time, then smooths with alpha 0.35 by default. If the prior smoothed speed is 3 m/s and the new raw speed is 5 m/s, the next smoothed value is 0.35 times 5 plus 0.65 times 3, or 3.7 m/s. The result in km/h is 13.32. Short reference intervals amplify noisy detections; smoothing reduces jitter at the cost of lag.

### Queue estimation

A queue candidate must belong to the lane, be a vehicle class, lie within its queue zone, and have a known speed at or below the stopped threshold. Unknown speed is excluded. Calibrated candidates are projected onto the lane direction, sorted by distance and clustered until a gap exceeds the configured maximum. Queue length is the distance span of that cluster plus a default vehicle length. For distances 2, 7 and 12 metres, a gap threshold allowing five-metre gaps, and vehicle length 4.5 metres, the result is 14.5 metres.

Without calibration or world positions the fallback is vehicle count multiplied by default vehicle length. That is a coarse estimate. The result is neither exact bumper-to-bumper ground truth nor guaranteed distance from the stop line. Two equal projected distances must not crash sorting; this review fixes that edge case.

### Occupancy and count semantics

In this implementation occupancy is the sum of selected track bounding-box areas divided by the lane polygon's image area, clamped to one. It is an image-area proxy. It does not compute an exact union of clipped polygons and is not loop-detector time occupancy. Overlapping boxes and perspective can bias it. The UI averages the lane ratios for its occupancy KPI.

Total interval count represents newly observed track identities during the interval; lane interval counts register entries or transitions into lanes. Active tracks is a current count and has different meaning. Track ID switches can inflate new-identity counts, so tracker quality affects analytics. This distinction is essential when comparing the output with a physical traffic counter.

### Online forecasting

The default forecast is EWMA plus a clipped linear trend, not a neural network. Volume per minute is interval count divided by interval seconds, multiplied by 60. An EWMA with alpha 0.25 updates the level with one quarter of the newest value and three quarters of the previous level. A recent least-squares slope estimates change per second. The forecast adds slope times 300, 600 or 900 seconds for the five-, ten- and fifteen-minute horizons and clamps volume and queue predictions to non-negative values.

Congestion score combines 0.55 times predicted queue divided by 50 with 0.45 times predicted volume divided by 60, clamped into zero to one. These are transparent heuristic scales, not calibrated probabilities of congestion. The ridge training path is separate: it learns lag-based coefficients and saves versioned model metadata. Training a ridge model does not automatically replace the online EWMA in PipelineRunner.

### Signal advisory

The controller's phase pressure is the sum of queue lengths in the phase's served lanes. It is a simplified queue-pressure heuristic, not a complete network backpressure calculation with downstream queues. It respects a minimum-green interval and uses a hysteresis ratio before preferring a challenger. Proposed green duration is bounded between the configured minimum and maximum and grows by 0.35 seconds per pressure unit above the minimum.

The maximum-green branch can choose the same highest-pressure phase again; it should not be described as guaranteeing fairness to all movements. Yellow and all-red values are recommendation metadata, not evidence of a hardware interlock or real signal-transition sequencer. ControlRecommendation explicitly carries simulation_only=true. No field traffic controller is operated.

## Tool choices, responsibilities and trade-offs

| Tool | Role in UrbanFlow | Why it is used / what it does not prove |
|---|---|---|
| Python | Pipeline, analytics, API and CLI | Shared numerical and CV ecosystem; CPU work still needs profiling |
| NumPy | Projection, vectors, statistics, forecasting | Efficient arrays and reproducible formulas |
| OpenCV | Images, video sources, calibration, rendering | Provides CV primitives; detections require a configured detector |
| Ultralytics | Optional learned object detection | Pretrained detector adapter; weights and real-data evaluation are separate |
| ONNX Runtime | Optional exported model execution | Portable inference; outputs must match adapter assumptions |
| BoxMOT | Optional tracking algorithms | Allows tracker comparisons on the same detections |
| FastAPI / Pydantic | HTTP endpoints and validated models | Typed contracts and generated OpenAPI |
| Uvicorn | ASGI server | Runs FastAPI and WebSocket connections |
| SQLAlchemy | Persistence abstraction | Memory is the default; database drivers are optional dependencies |
| Redpanda / Kafka | Event transport | Enables process-separated delivery; replay and idempotency still need design |
| React / TypeScript | Dashboard composition and UI state | Initial REST reads plus live updates |
| MapLibre / Recharts | Camera map and traffic charts | Geographic and historical presentation; add significant bundle weight |
| Prometheus / Grafana | Metrics collection and visualization | Measures service operations independently of the main dashboard |
| MLflow / OpenTelemetry | Optional reports and tracing | Require configured services; not enabled in the default demo |
| Docker / Helm | Packaging and deployment templates | Useful starting points; cluster deployment was not validated here |
| pytest / ESLint / TypeScript | Regression and web checks | Each validates a different layer rather than proving everything |

## Startup, daily operation and stopping safely

Run commands from the urbanflow-ai directory, not its parent Urbanflow. If uv is installed, use the README's uv commands. The verified environment also supports an isolated Python virtual environment:

```bash
python3 -m venv .venv
.venv/bin/pip install -e '.[dev]'
.venv/bin/urbanflow serve --demo --host 127.0.0.1 --port 8000
```

The --demo switch starts camera processing in the API process. Starting serve without it exposes the API but does not automatically start that processing. A separate worker with memory storage cannot share process-local records with the API. Use shared database and event infrastructure for separate processes, or the single-process demo for local learning.

In a second terminal:

```bash
cd web
npm install
npm run dev
```

Open http://localhost:5173 for the operator UI and http://localhost:8000/docs for the developer API explorer. Use a Node version matching .nvmrc; a build passing on a different version is not a guarantee that all dependencies support it. The web API and WebSocket URLs can be configured with VITE_API_URL and VITE_WS_URL. Vite variables are exposed to browser code, so do not place private credentials in them.

To stop each foreground server, press Ctrl+C in its terminal. To stop a Compose stack while preserving data volumes, run docker compose down. The Makefile's down target includes -v, which removes named volumes; inspect commands before using that target if you need retained records.

A localhost URL belongs to the machine where the browser runs. Opening the dashboard from another computer requires backend URL and CORS configuration for that setup. The current defaults are suitable for a local demo.

## Troubleshooting by symptom

| Symptom | Likely reason | Investigation |
|---|---|---|
| Connection refused | No listener, stopped process or wrong port | Read server output and call /health/ready |
| API works but no dashboard | The React server is separate | Start npm run dev inside web |
| No metrics or forecasts yet | Camera startup or no pipeline | Confirm --demo, camera config and worker logs |
| UI reports some requests failed | One or more initial reads failed, sometimes 404 before data exists | Inspect /docs and request status; live events may still arrive |
| Live channel closed | API stopped, wrong WS URL or network issue | Confirm /ws/live and environment configuration |
| Camera image missing | No derived snapshot yet or camera mismatch | Check camera IDs and snapshot directory |
| Memory records disappear | Process-local default storage | Install platform extra and configure persistent storage |
| Speed or queues look wrong | Calibration, geometry or tracking error | Inspect correspondences, units, lane polygons and track continuity |
| Remote dashboard cannot call API | localhost points to the viewer's machine or CORS differs | Set reachable API/WS URLs and allowed origins |
| Imports fail | Wrong interpreter or optional extra missing | Use .venv/bin/python and the required extra |

## Interview walkthrough and ownership

### A sixty-second project explanation

UrbanFlow turns traffic-camera frames into structured operational information. It separates ingestion, detection, tracking, geometry, analytics and forecasting, so camera and model choices can change without rewriting the downstream logic. FastAPI and WebSocket expose records to a React dashboard. The default deterministic demo validates pipeline behavior on a CPU. Optional adapters support learned models, external event infrastructure and persistent databases. Signal output is a simulation-only recommendation. My explanation of accuracy always identifies the dataset and evaluation profile.

### Questions to practise with the actual code

1. Where does execution start? Explain pyproject.toml's urbanflow entry point, cli.py, create_app and the lifespan-managed runtime.
2. What happens to one frame? Trace PipelineRunner._process_frame in order and distinguish perception from publishing and storage.
3. Why does tracking matter? A detector only observes the current frame; identity continuity enables speed, counts and incidents.
4. How do pixels become metres? Explain homography, coordinate units, ground-plane assumptions and calibration error.
5. What does queue length mean? Explain stopped candidates, projected clustering and fallback estimates.
6. Is the forecast learned? Distinguish the live EWMA/trend baseline from the separate ridge training command.
7. How does the UI remain live? Explain initial REST, the WebSocket envelope, snapshot replay and periodic JPEG refresh.
8. Does the control module change real lights? No; it returns simulation-only records and does not implement field actuation.
9. How would you scale it? Assign camera partitions to workers while preserving per-camera temporal state and sharing durable storage/events.
10. What did this review improve? Reproduce the equal-distance sorting problem and explain the stale camera-request and socket-cleanup fixes.
11. What is still unproven? Real-weather accuracy, deployment throughput, durable event guarantees and optional hardware profiles.
12. How would you prove a stronger claim? Choose annotated data, establish baselines, record hardware/configuration, and evaluate detection, tracking and analytics separately.

Only claim work you can explain and reproduce. A good demonstration shows configuration, a live metric, its generating code, an automated test and a limitation. That is more informative than listing every technology name.

## Maintenance and next improvements

Prioritize representative video and annotated operational measurements before claiming deployment accuracy. For reliability, measure slow WebSocket clients, API-worker failures, snapshot consistency and recovery after restarts. For the UI, add automated camera-switch and connection-loss scenarios, runtime payload validation and explicit data-freshness indicators. For deployment, add migrations, secrets, access controls, retention and backup procedures appropriate to the operator's environment.

The processing-latency metric in _process_frame is recorded after detection/tracking/analytics and before later rendering, snapshot writing and persistence. It is not full capture-to-browser latency. _known_tracks in aggregation can grow over long runs and deserves a retention design. Treat these as review findings and future work; they were not silently redefined or repaired in this edition.

The following source index records the exact local module symbols, configuration names and API declarations to support navigation. Pair it with the narrative implementation reference, which explains why those modules exist and how they interact.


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

Queue length is a semantic estimate, not simply the number of boxes. The engine uses lane membership, road-plane positions, configured queue zones, and cluster rules. Occupancy here is an instantaneous image-area proxy based on selected bounding boxes divided by lane polygon area, clamped to one; it is not time occupancy. Dwell time measures how long an object remains in a region. Each metric carries camera and time context so historical queries remain meaningful.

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
9. Finish with the limitation: the exercised synthetic functional tests passed, while real-world accuracy requires annotated public data and hardware-specific measurement.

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


## Source navigation index — Python modules

Generated from Python syntax trees. Entries show actual symbols and line numbers, not a claim that every branch was tested. Private helpers are included because they explain the internal call sequence.

### src/urbanflow/__init__.py

Package marker, imports, constants or module entry point; see the source for definitions.

SHA-256 prefix: dc314b2e4f7e53d5.

### src/urbanflow/__main__.py

Package marker, imports, constants or module entry point; see the source for definitions.

SHA-256 prefix: a9ea8a0c4a449297.

### src/urbanflow/analytics/__init__.py

Package marker, imports, constants or module entry point; see the source for definitions.

SHA-256 prefix: f126f0b2bfa8548c.

### src/urbanflow/analytics/aggregation.py

TrafficAggregator (line 12); methods __init__:13, update:23

SHA-256 prefix: 4057b86ddd88299a.

### src/urbanflow/analytics/drift.py

_distribution (line 12) | _jensen_shannon (line 20) | _psi (line 33) | DriftMonitor (line 39); methods __init__:40, inspect:46

SHA-256 prefix: a377896aa1fc84d3.

### src/urbanflow/analytics/engine.py

AnalyticsResult (line 18) | AnalyticsEngine (line 26); methods __init__:27, process:46

SHA-256 prefix: 835863d93237411f.

### src/urbanflow/analytics/geometry.py

point_in_polygon (line 8) | polygon_area (line 31) | normalize (line 41) | dot (line 48) | subtract (line 52) | add (line 56) | scale (line 60)

SHA-256 prefix: dc48c1ef8142b13e.

### src/urbanflow/analytics/incidents.py

IncidentDetector (line 19); methods __init__:20, detect:36, _can_emit:43, _stopped_vehicle_alerts:51, _wrong_way_alerts:95, _pedestrian_conflict_alerts:133

SHA-256 prefix: 45f21d2d6741bcf1.

### src/urbanflow/analytics/lanes.py

LaneRuntime (line 11) | LaneMap (line 20); methods __init__:21, assign:47, in_queue_zone:62

SHA-256 prefix: 8caaaa5ea824905d.

### src/urbanflow/analytics/queue.py

QueueStat (line 11) | QueueEstimator (line 18); methods __init__:19, estimate:23

SHA-256 prefix: 7757837405d145d6.

### src/urbanflow/analytics/trajectories.py

TrackSample (line 12) | TrajectoryStore (line 19); methods __init__:20, update:29, _reference_sample:67, displacement:81, lane_sequence:103, _prune:111

SHA-256 prefix: c76cea7ddcff8734.

### src/urbanflow/api/__init__.py

Package marker, imports, constants or module entry point; see the source for definitions.

SHA-256 prefix: d86617c3b3c2de31.

### src/urbanflow/api/app.py

BroadcastManager (line 41); methods __init__:42, connect:46, disconnect:51, broadcast:55 | RuntimeState (line 69) | StatusUpdate (line 82) | ReviewExportRequest (line 86) | _relay_events (line 91) | _load_cameras (line 99) | create_app (line 103)

SHA-256 prefix: 2bea26d67c0f7f9a.

### src/urbanflow/api/security.py

require_api_key (line 8) | actor_name (line 17)

SHA-256 prefix: 5c00de3b5d9447eb.

### src/urbanflow/cli.py

_settings_with_overrides (line 31) | serve (line 49) | _run_worker (line 66) | run_pipeline (line 119) | simulate_control (line 149) | calibrate (line 163) | train_forecast (line 181) | log_mlflow (line 197) | generate_demo_video (line 224)

SHA-256 prefix: 0bbfb609f5040e59.

### src/urbanflow/control/__init__.py

Package marker, imports, constants or module entry point; see the source for definitions.

SHA-256 prefix: 89535d6babbd33a9.

### src/urbanflow/control/max_pressure.py

MaxPressureController (line 9); methods __init__:12, recommend:20

SHA-256 prefix: 041042858cc77e38.

### src/urbanflow/control/simulator.py

QueueSimulationConfig (line 11) | QueueSimulationResult (line 24) | simulate (line 34) | bootstrap_ci (line 96) | compare_controllers (line 107)

SHA-256 prefix: de1c60b32e671674.

### src/urbanflow/control/sumo.py

SumoMapping (line 9) | SumoTraCIAdapter (line 15); methods __init__:18, start:22, step:32, queue_lengths:37, apply_phase:47, close:55

SHA-256 prefix: 2b8f60e4cc965219.

### src/urbanflow/domain/__init__.py

Package marker, imports, constants or module entry point; see the source for definitions.

SHA-256 prefix: 095357b0dfca1df0.

### src/urbanflow/domain/frame.py

FramePacket (line 11)

SHA-256 prefix: 7bbe84056eb96eae.

### src/urbanflow/domain/models.py

ObjectClass (line 15) | BBox (line 35); methods validate_extent:44, width:50, height:54, area:58, center:62, bottom_center:66, clip:69, iou:76 | Detection (line 88) | TrackedObject (line 97) | DetectorConfig (line 116) | TrackerConfig (line 136) | CalibrationConfig (line 147); methods validate_matrix:154 | LaneConfig (line 160) | ZoneConfig (line 172) | SignalPhaseConfig (line 177) | SignalConfig (line 186) | PrivacyConfig (line 193) | CameraConfig (line 202) | LaneMetric (line 219) | TrafficMetric (line 231) | AlertType (line 247) | AlertSeverity (line 256) | AlertStatus (line 262) | Alert (line 268) | ControlRecommendation (line 284) | DriftReport (line 299) | ReviewStatus (line 315) | ReviewItem (line 322) | AuditRecord (line 333) | euclidean (line 343) | ForecastPoint (line 346) | CongestionForecast (line 353) | CameraFleetConfig (line 361)

SHA-256 prefix: 0882bb50622e3a64.

### src/urbanflow/edge/__init__.py

Package marker, imports, constants or module entry point; see the source for definitions.

SHA-256 prefix: 15ff074ef8ab245e.

### src/urbanflow/edge/deepstream_bridge.py

DeepStreamMessageError (line 10) | parse_deepstream_message (line 14)

SHA-256 prefix: ff9c8820c19cfb9e.

### src/urbanflow/evaluation/__init__.py

Package marker, imports, constants or module entry point; see the source for definitions.

SHA-256 prefix: 1556996414541322.

### src/urbanflow/evaluation/latency.py

LatencyRecorder (line 9); methods add:12, summary:15

SHA-256 prefix: ae1bc790616b804b.

### src/urbanflow/evaluation/mot.py

evaluate_motmetrics (line 11) | run_trackeval (line 31)

SHA-256 prefix: 8ad0fe1b55f87e88.

### src/urbanflow/evaluation/operational.py

mean_absolute_error (line 9) | root_mean_squared_error (line 17) | binary_classification_metrics (line 25) | lane_count_error (line 51)

SHA-256 prefix: fb75d157b41cd75d.

### src/urbanflow/evaluation/report.py

_format_value (line 8) | build_markdown_report (line 16)

SHA-256 prefix: 3759022dc4d268f6.

### src/urbanflow/events/__init__.py

Package marker, imports, constants or module entry point; see the source for definitions.

SHA-256 prefix: 77ce9dc6e806b5a0.

### src/urbanflow/events/bus.py

EventBus (line 18); methods start:20, close:24, publish:28, subscribe:32 | MemoryEventBus (line 36); methods __init__:37, start:42, close:45, publish:49, _iter_events:56, subscribe:70 | KafkaEventBus (line 74); methods __init__:75, start:86, close:114, publish:119, _iter_events:129, subscribe:154 | create_event_bus (line 158)

SHA-256 prefix: 117c45093be77857.

### src/urbanflow/events/schemas.py

EventType (line 12) | EventEnvelope (line 35); methods to_bytes:44, from_bytes:48 | envelope_for (line 52)

SHA-256 prefix: 6ee9208a87ef43f0.

### src/urbanflow/forecasting/__init__.py

Package marker, imports, constants or module entry point; see the source for definitions.

SHA-256 prefix: 8f2b11cb0a74853d.

### src/urbanflow/forecasting/baseline.py

OnlineCongestionForecaster (line 10); methods __init__:13, update:18, _level_and_slope:53

SHA-256 prefix: 0015bf0c381bf309.

### src/urbanflow/forecasting/ridge.py

RidgeAutoregressiveModel (line 14); methods predict:25, save:40, load:44 | _feature_vector (line 48) | fit_ridge_autoregressive (line 54) | evaluate_holdout (line 95) | train_from_csv (line 118)

SHA-256 prefix: 113e4c9c5f3e89f5.

### src/urbanflow/ingestion/__init__.py

Package marker, imports, constants or module entry point; see the source for definitions.

SHA-256 prefix: 8eeb1457c83746c4.

### src/urbanflow/ingestion/base.py

VideoSource (line 9); methods __aiter__:11, close:15

SHA-256 prefix: 9c658b29ab689853.

### src/urbanflow/ingestion/factory.py

create_source (line 11)

SHA-256 prefix: 59557195988f683f.

### src/urbanflow/ingestion/opencv_source.py

OpenCVSource (line 17); methods __init__:20, _source_value:37, _open:40, _release:48, _read:53, _iter_frames:60, __aiter__:94, close:97

SHA-256 prefix: b34b10c91b2f2e6f.

### src/urbanflow/ingestion/synthetic.py

_LaneMotion (line 17) | _Actor (line 27) | SyntheticIntersectionSource (line 40); methods __init__:48, _phase:110, _is_green:120, _dimensions:125, _spawn_vehicle:138, _spawn_specials:158, _approach_stop_position:216, _move_actors:220, _enforce_following_gap:247, _inside_extended_frame:265, _bbox:268, _draw:276, _truth:319, _iter_frames:335, __aiter__:368, close:371

SHA-256 prefix: 2717b30cad68e5cd.

### src/urbanflow/logging.py

JsonFormatter (line 10); methods format:13 | configure_logging (line 29)

SHA-256 prefix: 94a96d3d8aa9dbf9.

### src/urbanflow/mlops/__init__.py

Package marker, imports, constants or module entry point; see the source for definitions.

SHA-256 prefix: 2d24ab53ca3fd922.

### src/urbanflow/mlops/mlflow_logger.py

_metric_key (line 16) | extract_numeric_metrics (line 22) | log_report_to_mlflow (line 57)

SHA-256 prefix: 45af2b8b45a6bd6b.

### src/urbanflow/observability/__init__.py

Package marker, imports, constants or module entry point; see the source for definitions.

SHA-256 prefix: 17fdd8ea1a81f32a.

### src/urbanflow/observability/metrics.py

PipelineMetrics (line 6); methods __init__:7

SHA-256 prefix: 91b73c4e81a72d4c.

### src/urbanflow/observability/tracing.py

configure_tracing (line 9)

SHA-256 prefix: df2d584bfd68ac2f.

### src/urbanflow/persistence/__init__.py

Package marker, imports, constants or module entry point; see the source for definitions.

SHA-256 prefix: 7b66fa05e04b8dc4.

### src/urbanflow/persistence/contracts.py

Repository (line 20); methods upsert_camera:21, mark_camera_seen:23, save_metric:25, save_alert:27, save_control:29, save_forecast:31, save_drift:33, save_review_item:35, save_audit:37, list_cameras:39, latest_metric:41, metric_history:43, list_alerts:50, update_alert_status:57, latest_control:59, latest_forecast:61, list_review_items:63, update_review_status:69

SHA-256 prefix: c3de559efdfb8636.

### src/urbanflow/persistence/database.py

Database (line 16); methods __init__:17, initialize:22, _initialize_timescale:28, session:45, close:54

SHA-256 prefix: d347247ead46dbbc.

### src/urbanflow/persistence/factory.py

StorageRuntime (line 14); methods ping:19, close:25 | create_storage (line 30)

SHA-256 prefix: 7c750ed1755dfbf2.

### src/urbanflow/persistence/memory.py

_redact_source_uri (line 21) | MemoryRepository (line 28); methods __init__:31, upsert_camera:42, mark_camera_seen:58, save_metric:65, save_alert:69, save_control:73, save_forecast:77, save_drift:81, save_review_item:85, save_audit:89, list_cameras:93, latest_metric:97, metric_history:102, list_alerts:119, update_alert_status:135, latest_control:143, latest_forecast:148, list_review_items:153, update_review_status:167

SHA-256 prefix: 7e68ff0ac39e649e.

### src/urbanflow/persistence/models.py

Base (line 10) | CameraRow (line 14) | TrafficMetricRow (line 27) | AlertRow (line 42) | ControlRecommendationRow (line 57) | ForecastRow (line 68) | DriftReportRow (line 78) | ReviewItemRow (line 88) | AuditLogRow (line 101)

SHA-256 prefix: 8cfc620785afb156.

### src/urbanflow/persistence/repository.py

_redact_source_uri (line 33) | UrbanFlowRepository (line 40); methods __init__:41, upsert_camera:44, mark_camera_seen:68, save_metric:76, save_alert:92, save_control:108, save_forecast:121, save_drift:133, save_review_item:145, save_audit:160, list_cameras:174, latest_metric:191, metric_history:199, list_alerts:219, update_alert_status:234, latest_control:243, latest_forecast:255, list_review_items:263, update_review_status:275

SHA-256 prefix: da87a003b0029dfd.

### src/urbanflow/pipeline/__init__.py

Package marker, imports, constants or module entry point; see the source for definitions.

SHA-256 prefix: eb9b54e1a29855ce.

### src/urbanflow/pipeline/runner.py

PipelineRunner (line 38); methods __init__:39, run:83, _process_frame:114, _annotate_plate_tokens:165, _persist_and_publish:200, _write_snapshot:277, _write_video:288, _rolling_fps:302, _publish:308, close:319 | MultiCameraSupervisor (line 329); methods __init__:330, run:333, close:338 | build_runner (line 342) | shutdown_supervisor (line 376)

SHA-256 prefix: d2564cd1897c2e29.

### src/urbanflow/privacy/__init__.py

Package marker, imports, constants or module entry point; see the source for definitions.

SHA-256 prefix: 34dfb73220a96d2a.

### src/urbanflow/privacy/anpr.py

ANPRResult (line 17) | PlateHasher (line 23); methods __init__:24, tokenize:27 | ANPRService (line 33); methods recognize:35 | NullANPRService (line 39); methods recognize:40 | TesseractANPRService (line 44); methods __init__:47, _recognize_sync:55, recognize:74 | create_anpr_service (line 78)

SHA-256 prefix: 2be80d562d736d66.

### src/urbanflow/privacy/redaction.py

_blur_region (line 9) | Redactor (line 21); methods __init__:22, apply:26

SHA-256 prefix: af35eeae043dd603.

### src/urbanflow/review/__init__.py

Package marker, imports, constants or module entry point; see the source for definitions.

SHA-256 prefix: eba81b191fa8e356.

### src/urbanflow/review/cvat.py

export_cvat_image_task (line 14)

SHA-256 prefix: 195adfbb71106012.

### src/urbanflow/review/service.py

ReviewService (line 12); methods __init__:13, create_from_low_confidence:25, create_from_alert:55, _eligible:72

SHA-256 prefix: d02beb56e6e38bde.

### src/urbanflow/settings.py

Settings (line 14); methods ensure_directories:44 | get_settings (line 52) | load_camera_configs (line 58) | load_camera_config (line 66)

SHA-256 prefix: 729c97a6204fdc2c.

### src/urbanflow/vision/__init__.py

Package marker, imports, constants or module entry point; see the source for definitions.

SHA-256 prefix: 515d908a371413c3.

### src/urbanflow/vision/calibration.py

Homography (line 14); methods from_config:18, image_to_world:24, direction_to_world:31 | estimate_homography (line 42) | write_calibration_yaml (line 60)

SHA-256 prefix: f2db537f5feaae5c.

### src/urbanflow/vision/detector.py

Detector (line 14); methods detect:16 | SyntheticTruthDetector (line 20); methods __init__:21, detect:25 | UltralyticsDetector (line 59); methods __init__:60, _predict:70, detect:102 | OnnxYoloDetector (line 106); methods __init__:109, _letterbox:123, _predict:145, detect:209 | create_detector (line 213)

SHA-256 prefix: c622fa6ccc4fc5e7.

### src/urbanflow/vision/reid.py

_IdentityRecord (line 11) | CrossCameraMatcher (line 19); methods __init__:22, assign:28, _upsert:65, _prune:88

SHA-256 prefix: a2bbf0a86f9e1f4e.

### src/urbanflow/vision/rendering.py

_poly (line 9) | _draw_text_box (line 13) | render_overlay (line 50)

SHA-256 prefix: f4de9cec2c4f834c.

### src/urbanflow/vision/tracker.py

MultiObjectTracker (line 15); methods update:17 | _Track (line 26) | IoUTracker (line 40); methods __init__:43, _match:48, update:73 | BoxMOTTracker (line 145); methods __init__:148, _update_sync:163, update:220 | create_tracker (line 228)

SHA-256 prefix: 5ebdf271c1bd2204.

## Source navigation index — interface, configuration and operations

### web/src

- `web/src/App.tsx`
- `web/src/api.ts`
- `web/src/components/AlertFeed.tsx`
- `web/src/components/CameraMap.tsx`
- `web/src/components/CameraPanel.tsx`
- `web/src/components/KpiCard.tsx`
- `web/src/components/SignalPanel.tsx`
- `web/src/components/TrafficChart.tsx`
- `web/src/hooks/useLiveFeed.ts`
- `web/src/main.tsx`
- `web/src/styles.css`
- `web/src/types.ts`
- `web/src/vite-env.d.ts`

### configs

- `configs/cameras/synthetic_fleet.yaml`
- `configs/cameras/synthetic_intersection.yaml`
- `configs/deepstream/README.md`
- `configs/deepstream/deepstream_app.template.txt`
- `configs/deepstream/msgconv_config.txt`
- `configs/experiments/domain_slices.yaml`
- `configs/experiments/edge_benchmark.yaml`
- `configs/experiments/tracker_comparison.yaml`
- `configs/sumo/mapping.yaml`

### infra

- `infra/docker/nginx.conf`
- `infra/grafana/dashboards/urbanflow-overview.json`
- `infra/grafana/provisioning/dashboards/default.yml`
- `infra/grafana/provisioning/datasources/prometheus.yml`
- `infra/helm/urbanflow/Chart.yaml`
- `infra/helm/urbanflow/templates/NOTES.txt`
- `infra/helm/urbanflow/templates/api-deployment.yaml`
- `infra/helm/urbanflow/templates/api-service.yaml`
- `infra/helm/urbanflow/templates/configmap.yaml`
- `infra/helm/urbanflow/templates/pvc.yaml`
- `infra/helm/urbanflow/templates/worker-deployment.yaml`
- `infra/helm/urbanflow/values.yaml`
- `infra/prometheus/prometheus.yml`

### scripts

- `scripts/benchmark_inference.py`
- `scripts/benchmark_pipeline.py`
- `scripts/check_benchmark_gate.py`
- `scripts/evaluate_operations.py`
- `scripts/export_onnx.py`
- `scripts/generate_forecast_data.py`
- `scripts/log_mlflow_run.py`
- `scripts/render_deepstream_config.py`
- `scripts/run_tracker_comparison.py`

### tests

- `tests/conftest.py`
- `tests/integration/test_api.py`
- `tests/integration/test_synthetic_pipeline.py`
- `tests/integration/test_synthetic_source.py`
- `tests/unit/test_aggregation_semantics.py`
- `tests/unit/test_calibration.py`
- `tests/unit/test_cli_reporting_and_adapters.py`
- `tests/unit/test_evaluation.py`
- `tests/unit/test_events_edge.py`
- `tests/unit/test_forecast_simulation.py`
- `tests/unit/test_mlflow_logger.py`
- `tests/unit/test_models_geometry.py`
- `tests/unit/test_privacy_review.py`
- `tests/unit/test_queue_control.py`
- `tests/unit/test_repository_ridge_review.py`
- `tests/unit/test_settings.py`
- `tests/unit/test_tracker.py`

## API declaration index

This list is extracted from create_app decorators. The schema at /docs remains the detailed request/response reference; /metrics is intentionally outside the OpenAPI schema.

- Line 184: `app.get("/")`
- Line 195: `app.get("/health/live")`
- Line 199: `app.get("/health/ready")`
- Line 211: `app.get("/metrics", include_in_schema=False)`
- Line 215: `app.get("/api/v1/cameras")`
- Line 220: `app.get("/api/v1/cameras/{camera_id}/snapshot")`
- Line 228: `app.get("/api/v1/metrics/latest")`
- Line 239: `app.get("/api/v1/metrics/history")`
- Line 248: `app.get("/api/v1/alerts")`
- Line 258: `app.patch("/api/v1/alerts/{alert_id}", dependencies=[Depends(require_api_key)])`
- Line 284: `app.get("/api/v1/control/latest")`
- Line 295: `app.get("/api/v1/forecasts/latest")`
- Line 306: `app.get("/api/v1/review/items")`
- Line 315: `app.patch("/api/v1/review/items/{review_id}", dependencies=[Depends(require_api_key)])`
- Line 341: `app.post("/api/v1/review/export", dependencies=[Depends(require_api_key)])`
- Line 369: `app.websocket("/ws/live")`

## Rebuilding this PDF

The editable report is docs/UrbanFlow_Complete_Project_Report.md. The renderer is docs/build_urbanflow_report_pdf.py. It uses ReportLab, DejaVu fonts, page numbers, a clickable contents page and PDF bookmarks. The original handbook PDF is a separate file.

```bash
.venv/bin/pip install "reportlab>=4,<5"
.venv/bin/python docs/build_urbanflow_report_pdf.py
```
