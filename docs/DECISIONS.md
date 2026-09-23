# Engineering decisions

## ADR-001 — synthetic source is a first-class backend

**Decision:** implement a deterministic synthetic intersection rather than ship only a sample MP4.

**Why:** CI can exercise queue, wrong-way, stopped-vehicle, conflict, forecasting and control paths without data licensing or model downloads. Synthetic results are explicitly excluded from accuracy claims.

## ADR-002 — common detection/tracking domain models

**Decision:** detector/tracker adapters return UrbanFlow Pydantic models.

**Why:** analytics and persistence remain independent of Ultralytics, ONNX, BoxMOT and DeepStream. The cost is some serialization/conversion overhead; high-throughput edge deployments can use a native/vectorized implementation behind the same event contract.

## ADR-003 — camera-level sequential state

**Decision:** process each camera sequentially and scale across cameras.

**Why:** tracking and trajectory analytics are temporal state machines. Parallelizing arbitrary frames risks ordering bugs and identity corruption.

## ADR-004 — advisory control only

**Decision:** no field-controller protocol or actuation code.

**Why:** traffic signals are safety-critical. The portfolio demonstrates decision algorithms and stochastic evaluation without implying certification.

## ADR-005 — current DeepStream profile, no deprecated PyDS dependency

**Decision:** keep the application core portable and integrate current DeepStream through metadata/event contracts.

**Why:** NVIDIA has consolidated DeepStream into a unified repository and recommends Service Maker for new Python work. This avoids a hard dependency on deprecated Python bindings while preserving an edge path.
