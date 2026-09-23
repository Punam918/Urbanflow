# UrbanFlow AI

**GPU-ready multi-camera traffic intelligence, operational analytics, congestion forecasting and simulation-only adaptive signal control.**

UrbanFlow AI is a portfolio capstone that demonstrates the complete computer-vision lifecycle: video ingestion, detection, multi-object tracking, camera calibration, road-plane analytics, incident detection, streaming, storage, APIs, a live operations UI, evaluation, privacy controls and deployment. The default synthetic intersection uses an in-memory store and runs without model downloads or GPU hardware; real video, RTSP, Ultralytics, ONNX, BoxMOT, DeepStream and SUMO are optional profiles.

> **Safety boundary:** control output is advisory and simulation-only. The project does not connect directly to a field traffic controller, law-enforcement workflow or live enforcement database.

## What is implemented

| Layer | Included behavior |
|---|---|
| Ingestion | Deterministic synthetic intersections, video files and reconnecting RTSP through OpenCV |
| Perception | Synthetic ground truth, Ultralytics detector, generic ONNX-YOLO adapter, IoU baseline tracker and BoxMOT tracker adapter |
| Calibration | 3×3 homography estimation, reprojection error and image-to-road projection |
| Analytics | Lane assignment, speed, interval counts, occupancy, queue clustering, trajectories, dwell time and turning/lane transitions |
| Incidents | Stopped vehicle, wrong-way movement, pedestrian conflict and camera-quality degradation |
| Forecasting | Online 5/10/15-minute baseline and a versioned ridge autoregressive training/evaluation path |
| Control | Safeguarded max-pressure advisory plus stochastic fixed-time comparison with bootstrap intervals |
| Platform | Async event bus, Kafka/Redpanda profile, SQLite/TimescaleDB, FastAPI, WebSocket updates and Prometheus metrics |
| Operator experience | React/TypeScript/MapLibre dashboard, Grafana dashboard and CVAT image-task export |
| Privacy | Person/plate redaction, source-URI credential masking, raw-retention defaults, HMAC plate tokens and audit records |
| MLOps | Versioned JSON reports, report hashes, optional MLflow logging, OpenTelemetry hooks and CI gates |
| Delivery | Docker Compose, Helm skeleton, typed Python, tests, linting, CI and benchmark gates |

## Architecture

```mermaid
flowchart LR
    A[RTSP / file / synthetic cameras] --> B{Ingestion profile}
    B -->|Portable| C[OpenCV async source]
    B -->|NVIDIA edge| D[DeepStream 9.1 / GStreamer]
    C --> E[Detector]
    D --> F[TensorRT detector + tracker]
    E --> G[IoU / ByteTrack / BoT-SORT / DeepOCSORT]
    F --> H[Kafka metadata contract]
    G --> I[Road-plane analytics]
    H --> I
    I --> J[Speed / count / occupancy / queue]
    I --> K[Stopped / wrong-way / conflict]
    I --> L[Drift + review]
    J --> M[Congestion forecasting]
    J --> N[Max-pressure advisory]
    K --> O[Redpanda / memory event bus]
    L --> O
    M --> O
    N --> O
    O --> P[(TimescaleDB / SQLite)]
    P --> Q[FastAPI + WebSocket]
    Q --> R[React / MapLibre]
    Q --> S[Prometheus / Grafana]
    N --> T[SUMO / stochastic control evaluation]
```

The application core deliberately does not depend on DeepStream Python bindings. NVIDIA's current unified DeepStream repository contains the 9.1 sources, Service Maker, reference applications and YOLO/TensorRT tooling; the old reference-app repository now redirects users there. The optional profile in `configs/deepstream/` follows that boundary.

## Run in five minutes

Prerequisites: Python 3.11–3.13 and [`uv`](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/your-user/urbanflow-ai.git
cd urbanflow-ai
uv sync
uv run urbanflow serve --demo --host 0.0.0.0 --port 8000
```

The zero-dependency demo store is process-local. For durable local SQLite install the platform drivers and set `URBANFLOW_DATABASE_URL=sqlite+aiosqlite:///./artifacts/urbanflow.db`.

Open:

- API and OpenAPI: `http://localhost:8000/docs`
- health: `http://localhost:8000/health/ready`
- live redacted snapshot: `http://localhost:8000/api/v1/cameras/demo-intersection-01/snapshot`
- Prometheus metrics: `http://localhost:8000/metrics`

In another terminal:

```bash
cd web
npm install
npm run dev
```

Open `http://localhost:5173`.

### One-command platform stack

```bash
docker compose up --build
```

Services:

| Service | URL |
|---|---|
| Operations dashboard | `http://localhost:3000` |
| FastAPI | `http://localhost:8000/docs` |
| Prometheus | `http://localhost:9090` |
| Grafana | `http://localhost:3001` |
| Redpanda Kafka endpoint | `localhost:19092` |
| TimescaleDB | `localhost:5432` |

Local credentials in `docker-compose.yml` are for demonstration only.

## Common commands

```bash
# Run two synthetic camera workers without the API
uv run urbanflow run \
  --config configs/cameras/synthetic_fleet.yaml \
  --no-realtime \
  --duration-s 35

# Generate a narrated-demo-ready MP4 with overlays and privacy redaction
uv run urbanflow generate-demo-video \
  --output artifacts/urbanflow_demo.mp4 \
  --duration-s 35

# Measure portable end-to-end throughput and latency
uv run python scripts/benchmark_pipeline.py \
  --frames 300 \
  --output artifacts/reports/pipeline_benchmark.json

# Compare fixed-time and max-pressure control over multiple random seeds
uv run urbanflow simulate-control \
  --seeds 30 \
  --duration-s 1800 \
  --output artifacts/reports/control_simulation.json

# Create reproducible forecasting data and train a transparent baseline
uv run python scripts/generate_forecast_data.py --output data/forecast/demo.csv
uv run urbanflow train-forecast \
  --input-csv data/forecast/demo.csv \
  --output artifacts/models/queue_forecast.json

# Estimate a homography from measured point correspondences
uv run urbanflow calibrate \
  --correspondences data/calibration/demo_correspondences.csv \
  --output artifacts/calibration.yaml

# Log a completed JSON report and its config to an optional MLflow server
uv sync --extra mlops
uv run urbanflow log-mlflow \
  --report artifacts/reports/pipeline_benchmark.json \
  --config configs/experiments/edge_benchmark.yaml \
  --experiment urbanflow-edge \
  --tag profile=synthetic-cpu

# Quality gates
uv sync --extra dev
uv run ruff check .
uv run ruff format --check .
uv run mypy src/urbanflow
uv run pytest --cov=urbanflow
```

## Real camera configuration

Copy the sample and change only configuration; no Python edit is required.

```yaml
id: berlin-demo-01
name: Public demonstration camera
source_uri: ${RTSP_URI}
fps_hint: 15
loop: false

detector:
  backend: ultralytics       # synthetic | ultralytics | onnx
  model: models/yolo11s-traffic.pt
  confidence: 0.30
  image_size: 960
  device: cuda:0

tracker:
  backend: bytetrack         # iou | bytetrack | botsort | deepocsort | ocsort
  reid_weights: models/osnet_x0_25_msmt17.pt
  device: cuda:0
  half: true

calibration:
  homography:
    - [0.0121, -0.0012, -5.2]
    - [0.0004, -0.0180, 18.7]
    - [0.0000, -0.0001, 1.0]

lanes:
  - id: northbound_1
    name: Northbound lane 1
    polygon: [[420, 720], [610, 720], [550, 250], [500, 250]]
    queue_zone: [[420, 720], [610, 720], [565, 390], [460, 390]]
    stop_line: [[455, 395], [565, 395]]
    direction_image: [0, -1]
```

Use the included `configs/cameras/rtsp_camera.example.yaml` template. Copy `.env.example` to `.env`, replace `RTSP_URI` locally, then install the ML profile and start the camera pipeline:

```bash
cp .env.example .env
# Edit .env and set RTSP_URI. This file is ignored by Git.
uv sync --extra ml --extra dev
uv run urbanflow serve --demo \
  --config configs/cameras/rtsp_camera.example.yaml \
  --host 127.0.0.1 --port 8000
```

UrbanFlow expands `${VARIABLE}` placeholders in camera YAML from the process environment or local `.env`. Startup fails with a clear message when a required variable is missing. Never commit real RTSP credentials. Replace the example calibration, lane polygons, queue zones, stop lines and coordinates with values measured for the real camera before interpreting physical metrics.

## Perception profiles

### Portable CPU baseline

The default configuration uses synthetic detections and the internal IoU tracker. This profile is deterministic, fast to test and useful for validating analytics independently of model quality.

### PyTorch / BoxMOT experiment profile

```bash
uv sync --extra ml --extra evaluation --extra dev
uv run urbanflow run \
  --config configs/cameras/your_video.yaml \
  --detector ultralytics \
  --tracker bytetrack
```

The tracker experiment script freezes detections once and reuses exactly the same detection cache for ByteTrack, BoT-SORT and DeepOCSORT. This prevents detector variance from contaminating the tracking comparison:

```bash
uv run python scripts/run_tracker_comparison.py \
  --video data/demo/intersection.mp4 \
  --detector yolo11s.pt \
  --trackers bytetrack botsort deepocsort \
  --output-dir artifacts/tracker_comparison
```

Install the official TrackEval separately and pass its path to the evaluation wrapper for HOTA, MOTA and IDF1. The repository does not vendor TrackEval or third-party tracker source code.

### ONNX and TensorRT

```bash
uv sync --extra ml --extra edge
uv run python scripts/export_onnx.py \
  --model models/yolo11s-traffic.pt \
  --output models/yolo11s-traffic.onnx \
  --image-size 960

uv run python scripts/benchmark_inference.py \
  --model models/yolo11s-traffic.onnx \
  --input data/demo/intersection.mp4 \
  --backend onnx \
  --warmup 30 \
  --frames 500
```

TensorRT engine generation belongs in the target NVIDIA container because TensorRT plans are hardware- and version-sensitive. Record GPU, driver, CUDA, TensorRT, precision, shape profile, calibration set hash and power mode with every result.

### DeepStream 9.1

Render a target-specific `deepstream-app` configuration with `scripts/render_deepstream_config.py`. This path requires NVIDIA hardware, a compatible driver/CUDA/TensorRT stack and DeepStream runtime assets; CPU CI does not claim to validate it.

## Experiment program

The experiment configurations live in `configs/experiments/` and define controlled factors, datasets, metrics and reproducibility settings.

| Experiment | Controlled factors | Primary metrics |
|---|---|---|
| Detector baseline | model, input size, confidence, domain | mAP50–95, recall, latency, memory |
| Tracker comparison | fixed detections, tracker, ReID, tuning seed | HOTA, IDF1, MOTA, ID switches, FPS |
| Calibration and speed | correspondence set, smoothing window | reprojection error, speed MAE in km/h |
| Queue estimation | stop threshold, cluster gap, domain | queue-length MAE and vehicle-count error |
| Incident rules | event threshold, duration, confidence | event precision/recall, detection delay |
| Domain slices | day, night, rain, blur, compression | all metrics by domain and worst-group gap |
| Edge optimization | PyTorch, ONNX, TensorRT FP16/INT8 | throughput, p50/p95 latency, GPU memory, power |
| Forecasting | persistence, EWMA, ridge, optional sequence model | MAE by 5/10/15-minute horizon |
| Signal control | fixed, max-pressure, optional SUMO controller | queue, delay, throughput over many seeds |

Every comparison must report the exact data split, seed set, hardware, software versions, confidence intervals and failed runs. A single favorable simulation is not evidence.

## Evaluation outputs

The repository creates machine-readable JSON and Markdown artifacts rather than embedding invented numbers in this README.

| Required result | Command / artifact |
|---|---|
| Detector mAP50–95 | external YOLO/COCO evaluation; import JSON into `artifacts/reports/` |
| HOTA, IDF1, MOTA | `scripts/run_tracker_comparison.py` + TrackEval wrapper |
| Lane count error | `scripts/evaluate_operations.py --task counts` |
| Speed MAE | `scripts/evaluate_operations.py --task speed` |
| Queue MAE | `scripts/evaluate_operations.py --task queue` |
| Incident precision/recall | `scripts/evaluate_operations.py --task incidents` |
| p50/p95 latency and FPS | `scripts/benchmark_pipeline.py` and `scripts/benchmark_inference.py` |
| GPU memory per stream | edge benchmark profile; record `nvidia-smi` or tegrastats output |
| Domain breakdown | `configs/experiments/domain_slices.yaml` |
| Signal comparison | `urbanflow simulate-control` or SUMO experiment adapter |

The included portable synthetic profile is validated separately so its numbers cannot be confused with real-camera model accuracy: 38 tests passed, combined coverage is 72.89%, and the 300-frame CPU pipeline gate measured 147.10 FPS with 3.175 ms p95 processing latency. These values exercise synthetic detections and application overhead, not neural-network inference. The machine-readable summary is stored in `artifacts/reports/validation_summary.json`.

A portfolio release should extend this evidence with a versioned benchmark report generated on the candidate's actual hardware and public evaluation clips.

## Repository layout

```text
urbanflow-ai/
├── configs/                  camera, experiment, DeepStream and SUMO configuration
├── data/                     small public/demo metadata; large media is not committed
├── docs/                     architecture, planning, experiments, safety and decisions
├── infra/                    Docker, Prometheus, Grafana and Helm deployment assets
├── scripts/                  benchmarks, exports and reproducible experiment entrypoints
├── src/urbanflow/
│   ├── analytics/            lanes, trajectories, speed, queue, incidents and drift
│   ├── api/                  REST, WebSocket, auth boundary and CVAT export
│   ├── control/              max-pressure recommendation and simulation
│   ├── edge/                 DeepStream metadata normalization contract
│   ├── evaluation/           operational, MOT and latency evaluation
│   ├── events/               versioned event envelopes and memory/Kafka buses
│   ├── forecasting/          online and trainable baselines
│   ├── ingestion/            synthetic, file and RTSP sources
│   ├── mlops/                optional MLflow report logging
│   ├── persistence/          SQLAlchemy schema and repository
│   ├── pipeline/             end-to-end orchestration
│   ├── privacy/              redaction and plate tokenization
│   ├── review/               low-confidence review and CVAT export
│   └── vision/               detector, tracker, ReID, calibration and rendering
├── tests/                    unit and integration tests
└── web/                      React operations dashboard
```

## Privacy and responsible use

Defaults are deliberately conservative:

- people and plates are blurred in operator snapshots and rendered video;
- raw-frame storage is disabled;
- source URIs are credential-masked before persistence;
- plate strings are not stored by default; optional enforcement mode hashes identifiers with a deployment secret;
- review exports are explicit and auditable;
- adaptive control is simulation-only;
- the project does not infer protected attributes or individual behavior.

A real deployment requires a lawful basis, data-protection impact assessment, signage and policy review, retention enforcement, access control, encryption, incident response and independent safety validation.

## What this repository does not claim

- It is not a certified traffic controller.
- It does not guarantee “real-time” on hardware that was not measured.
- Synthetic data does not validate real-world accuracy.
- Approximate monocular speed is only defensible after site-specific calibration and ground-truth evaluation.
- Cross-camera ReID is an opt-in research adapter, not proof of persistent identity accuracy.
- ANPR is disabled by default and the included interface is not an enforcement-grade recognizer.
- DeepStream, TensorRT INT8 and SUMO integration require external runtimes and target-specific validation.

## References used as infrastructure and research foundations

- NVIDIA DeepStream unified repository: `github.com/NVIDIA/DeepStream`
- NVIDIA legacy Python samples: `github.com/NVIDIA-AI-IOT/deepstream_python_apps`
- BoxMOT tracker/evaluation toolbox: `github.com/mikel-brostrom/boxmot`
- SUMO controller collection: `github.com/DerKevinRiehl/sumoITScontrol`
- TrackEval: `github.com/JonathonLuiten/TrackEval`
- CVAT: `github.com/cvat-ai/cvat`

No source from these projects is copied into UrbanFlow AI. Integration is through published package/runtime interfaces and documented metadata contracts; review each dependency's license before distribution.

## Roadmap and portfolio release checklist

Before publishing the repository in a portfolio:

1. Add one legally shareable public traffic clip and its source/license metadata.
2. Annotate detector, tracking, speed, queue and incident ground truth.
3. Run all experiments on named hardware and commit the reports, not model weights or private video.
4. Capture the dashboard and Grafana with real measured data.
5. Record a 2–4 minute demo and explain one failure case.
6. Replace `your-user` in package metadata, Helm values and documentation.

## License

Apache License 2.0 for UrbanFlow AI source code. Third-party models, datasets, runtimes and services retain their own licenses and terms.
