# Validation report

**Validation date:** 2026-08-04  
**Release:** UrbanFlow AI `0.1.0`  
**Purpose:** evidence for the portable, synthetic CPU profile included in this repository.

## Scope and claim boundary

This report validates the repository's deterministic synthetic-camera path, core analytics, APIs, forecasting baseline, stochastic signal-control simulator, configuration rendering, and generated demonstration media. It does **not** claim traffic-scene accuracy, production readiness, DeepStream/TensorRT performance, or safety for field traffic control.

The synthetic detector emits perturbed simulator truth. Its speed is useful for regression and pipeline-overhead checks only; it is not comparable to YOLO, RT-DETR, ONNX Runtime, TensorRT, or DeepStream inference.

## Validation environment

| Item | Value |
|---|---|
| Python | 3.13.5 |
| OS/kernel | Linux 6.12.13, x86_64, glibc 2.41 |
| Logical CPUs | 5 |
| Memory | 5.93 GiB |
| GPU | Not available in this validation environment |
| Demo source | Deterministic synthetic intersection, 1280×720 at 15 FPS |

## Automated tests

Command:

```bash
PYTHONPATH=src pytest --cov=urbanflow --cov-branch \
  --cov-report=term-missing \
  --cov-report=json:artifacts/reports/coverage.json
```

Result:

| Measure | Result |
|---|---:|
| Tests | **38 passed** |
| Combined line/branch coverage | **72.89%** |
| Statement coverage | 76.25% |
| Branch coverage | 56.34% |
| Configured coverage gate | 70% — passed |

The suite covers the synthetic source and pipeline, API routes, calibration, geometry, queue semantics, traffic-volume entry semantics, trajectories, incidents, forecasting, controllers, persistence contracts, privacy/redaction, CVAT review export, DeepStream event envelopes, CrossCameraMatcher behavior, optional MLflow report logging, and CLI/reporting paths.

Artifacts:

- `artifacts/reports/test_output.txt`
- `artifacts/reports/coverage.json`


## Runtime API smoke test

A live process was started with the default synthetic profile:

```bash
PYTHONPATH=src python -m urbanflow serve --demo \
  --host 127.0.0.1 --port 8765
```

The smoke test confirmed:

- `/health/live` returned HTTP 200;
- `/health/ready` returned `status=ready`, the memory repository, the memory event bus, one configured camera, and an active demo pipeline;
- `/api/v1/cameras` returned the redaction-safe camera configuration;
- `/api/v1/metrics/latest` returned a metric after the first aggregation interval;
- `/metrics` exposed 84 Prometheus text lines containing UrbanFlow metrics;
- the process shut down cleanly.

## Portable end-to-end pipeline benchmark

Command:

```bash
PYTHONPATH=src python scripts/benchmark_pipeline.py \
  --frames 300 \
  --output artifacts/reports/pipeline_benchmark.json
```

This path includes frame generation, synthetic detections, tracking, lane analytics, speed/queue calculations, incidents, privacy redaction, event creation, and in-memory persistence.

| Measure | Result |
|---|---:|
| Frames | 300 |
| Elapsed time | 2.039 s |
| Sustained throughput | **147.10 FPS** |
| Mean per-frame processing latency | 1.792 ms |
| p50 latency | 1.422 ms |
| p95 latency | **3.175 ms** |
| p99 latency | 12.664 ms |
| Maximum latency | 25.494 ms |
| RSS increase | 18.23 MiB |

The repository's demonstration gate requires at least 10 FPS and p95 latency below 100 ms for this synthetic CPU profile; both conditions passed. This is a functional performance regression gate, not a real-camera benchmark.

Artifacts:

- `artifacts/reports/pipeline_benchmark.json`
- `artifacts/reports/benchmark_gate.txt`

## Synthetic detector microbenchmark

| Measure | Result |
|---|---:|
| Warm-up frames | 20 |
| Measured frames | 200 |
| Mean detections per frame | 10.485 |
| Mean adapter latency | 0.103 ms |
| p95 adapter latency | 0.146 ms |
| Inference-only calculation | 9,694.47 FPS |
| Whole benchmark loop | 1,037.69 FPS |
| RSS increase | 6.87 MiB |

These values measure the synthetic adapter and benchmark harness. They must never be presented as neural-network detector throughput.

Artifact: `artifacts/reports/inference_benchmark.json`

## Camera calibration demonstration

A homography was estimated from the public demonstration correspondences in `data/calibration/demo_correspondences.csv`.

| Measure | Result |
|---|---:|
| Mean image-space reprojection error | **15.093 px** |
| World unit | metre |
| Calibration source | Manual correspondences |

This demonstration checks the calibration workflow and serialization. A real deployment must use accurately surveyed points distributed across the operational road plane and must report held-out or independently checked calibration error.

Artifact: `artifacts/calibration.yaml`

## Queue forecasting demonstration

A transparent ridge autoregressive baseline was trained on generated queue data and evaluated on a chronological holdout beginning at index 2,304.

| Horizon | Holdout samples | MAE |
|---|---:|---:|
| 5 minutes | 561 | **3.636 m** |
| 10 minutes | 561 | **5.115 m** |
| 15 minutes | 561 | **6.090 m** |

The data are synthetic and the results validate the training, persistence, and evaluation workflow. They are not evidence of forecasting accuracy on a city network.

Artifacts:

- `artifacts/models/queue_forecast.json`
- `artifacts/models/queue_forecast.evaluation.json`
- `data/forecast/demo.csv`

## Signal-control simulation

The included queue simulator compared fixed timing with a safeguarded max-pressure policy over 30 declared random seeds, 1,800 simulated seconds per controller and seed.

| Controller | Mean total delay (vehicle-s) | 95% bootstrap CI | Mean queue | Mean throughput | Mean phase changes |
|---|---:|---:|---:|---:|---:|
| Fixed | 253,239.25 | [241,866.97, 265,029.23] | 140.688 | 848.793 | 60.0 |
| Max pressure | 259,360.74 | [248,748.73, 270,169.41] | 144.089 | 855.647 | 59.8 |

In this deliberately simple demand/service model, max pressure produced **2.42% more total delay** than fixed timing while producing slightly higher mean throughput. The negative result is retained intentionally: the experiment demonstrates that an adaptive policy is not automatically superior and that controller claims require scenario design, multiple seeds, paired statistics, and SUMO follow-up.

Artifact: `artifacts/reports/control_simulation.json`

## Generated portfolio media

| Artifact | Details |
|---|---|
| `artifacts/urbanflow_demo.mp4` | MPEG-4, 1280×720, 15 FPS, 120 frames, 8.0 seconds |
| `artifacts/snapshots/demo-intersection-01.jpg` | Redacted/annotated 1280×720 operator snapshot |
| `artifacts/deepstream/deepstream_app.txt` | Rendered example configuration using a non-routable example RTSP URI |

## Static and structural checks

The final source tree was checked for:

- valid Python syntax across `src/`, `tests/`, and `scripts/`;
- parseable JSON, TOML, and non-templated YAML files;
- TypeScript/TSX transpilation syntax across the dashboard source and configuration files;
- no Python source lines longer than the configured 120-character limit;
- a PEP 517 wheel build and wheel-content check using the declared `setuptools` backend;
- no credential-like secrets beyond explicit redaction examples and unit-test fixtures; no local virtual environments, bytecode, test caches, or generated human-review images;
- a valid MP4 container through `ffprobe`;
- an intact ZIP archive through `unzip -t`.

## Checks configured but not executed locally

The repository includes CI jobs for Ruff, Ruff formatting, mypy, the Python 3.11–3.13 test matrix, frontend lint/build, benchmark gates, and Docker image creation. The following could not be executed in this sandbox and therefore remain target-environment validations:

1. **Fresh dependency resolution:** the sandbox's private Python registry did not expose public runtime packages such as FastAPI. Tests used the environment's preinstalled runtime dependencies. The declared `setuptools` backend did build an installable wheel without build isolation, and that wheel's CLI was smoke-tested, but a clean `uv sync` must run against public PyPI or a complete organizational mirror.
2. **Ruff and mypy:** the sandbox registry did not expose these tools. Their configurations and CI commands are included, but local success is not claimed.
3. **Full frontend install/build:** the sandbox npm mirror did not expose all public React/MapLibre packages. TypeScript/TSX source syntax was transpiled successfully, but `npm install`, ESLint, and the Vite production bundle must run in normal CI or a machine with public npm access.
4. **Docker Compose and Helm:** Docker/Kubernetes/Helm executables were unavailable here. Compose and chart files are provided, while `docker compose config`, `helm lint`, `helm template`, cluster admission, and rollout checks remain target-environment validations.
5. **DeepStream/TensorRT:** no compatible NVIDIA GPU/runtime was available. The repository provides a DeepStream 9.1 configuration profile and event-envelope bridge, not fabricated GPU measurements.
6. **SUMO/TraCI:** the stochastic simulator was validated; the external SUMO adapter and network mapping require a local SUMO installation and a real `.sumocfg` scenario.
7. **Real-camera accuracy:** mAP50–95, HOTA, IDF1, MOTA, lane count error, speed MAE, queue MAE, incident precision/recall, day/night/rain slices, ANPR quality, and cross-camera ReID accuracy require labeled traffic data and are deliberately left as experiment gates rather than invented numbers.

## Required next evidence before claiming a field-ready system

A portfolio release using real traffic video should add:

- a dataset card, annotation protocol, license and camera/time/domain splits;
- detector metrics on a held-out test set;
- tracker comparison using frozen detections and TrackEval;
- speed measurements from radar or a synchronized measured segment;
- independently annotated queue endpoints and vehicle counts;
- interval-level incident labels and alert-delay reporting;
- PyTorch, ONNX, TensorRT FP16/INT8, and DeepStream measurements on named hardware;
- privacy review on representative plates/faces and a retention audit;
- SUMO controller results over declared scenarios and paired seed-level statistics;
- load, restart, backpressure, and recovery tests for the multi-service deployment.
