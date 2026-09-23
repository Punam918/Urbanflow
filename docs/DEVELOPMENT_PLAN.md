# Development plan

The plan is milestone-driven. A milestone is complete only when its tests, metrics and evidence artifacts exist.

## Milestone 0 — repository and deterministic vertical slice

**Goal:** one command creates frames, tracks objects, computes metrics, persists them and exposes an API.

Deliverables:

- typed package under `src/urbanflow`;
- synthetic source with reproducible seeds and scripted incidents;
- IoU tracker and analytics interfaces;
- process-local memory persistence, optional SQLite, FastAPI and WebSocket;
- unit/integration tests;
- CI and Docker image.

Exit evidence: `pytest`, benchmark JSON, demo video and OpenAPI screenshot.

## Milestone 1 — real-video perception baseline

**Goal:** replace synthetic truth with a measured detector/tracker baseline.

Tasks:

- choose a legally shareable traffic dataset and record its license;
- define train/validation/test and day/night/rain slices;
- annotate objects and MOT identities in CVAT;
- train or fine-tune the detector;
- evaluate PyTorch inference and freeze detection caches;
- compare ByteTrack, BoT-SORT and DeepOCSORT on identical detections.

Exit evidence: model card, dataset card, mAP report, HOTA/IDF1/MOTA table, error montage and exact configurations.

## Milestone 2 — calibrated operational analytics

**Goal:** prove that boxes become credible road measurements.

Tasks:

- collect at least six non-collinear road-plane correspondences per camera;
- measure reprojection error and repeatability;
- annotate speed intervals and queue endpoints;
- tune speed smoothing and queue clustering only on validation data;
- evaluate count, speed and queue error on held-out clips;
- report uncertainty and failure conditions.

Exit evidence: calibration sheet, speed MAE, queue MAE, lane-count error and sample trajectories.

## Milestone 3 — incident evaluation and human review

**Goal:** detect operationally meaningful events without hiding false alarms.

Tasks:

- define event semantics and minimum duration;
- create positive and hard-negative clips;
- evaluate event precision, recall and time-to-detect;
- save bounded evidence artifacts;
- route low-confidence events to review and export to CVAT;
- track review outcomes and retraining candidates.

Exit evidence: confusion matrix, per-event table, review UI screenshot and documented threshold rationale.

## Milestone 4 — forecasting and signal simulation

**Goal:** connect perception to decisions while preserving a safe boundary.

Tasks:

- create time-indexed lane-state features with no future leakage;
- compare persistence, EWMA and ridge baselines by horizon;
- add SUMO network mapping and demand calibration;
- compare fixed timing, max-pressure and selected library controllers over many seeds;
- report mean, standard deviation, confidence intervals and adverse scenarios;
- test robustness to missed detections and biased counts.

Exit evidence: forecast report, stochastic control report and a documented “do not actuate” boundary.

## Milestone 5 — edge optimization and platform proof

**Goal:** demonstrate measured deployment engineering.

Tasks:

- export ONNX and validate output parity;
- build TensorRT FP16 and INT8 engines on target hardware;
- benchmark streams per GPU, latency, memory, power and dropped frames;
- deploy DeepStream metadata to Redpanda;
- load test APIs and WebSockets;
- add OpenTelemetry traces and alerting;
- deploy the Helm chart to a small cluster.

Exit evidence: hardware manifest, benchmark table, Grafana screenshots, load-test results and deployment runbook.
