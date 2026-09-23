# Architecture

## Design goals

UrbanFlow separates **perception**, **operational semantics** and **decision support**. A detector/tracker can be replaced without rewriting queue or incident rules; a deployment can replace OpenCV with DeepStream without rewriting the API; a controller can be evaluated against the same aggregated lane state without direct actuation.

## Runtime paths

### Local demonstrator

1. `SyntheticIntersectionSource` emits frames plus hidden truth detections.
2. `SyntheticTruthDetector` adds configured miss/noise behavior.
3. `IoUTracker` creates identities.
4. `AnalyticsEngine` assigns lanes, projects road-plane coordinates, estimates motion, computes queues and emits incidents.
5. `PipelineRunner` redacts frames, stores operational records and publishes versioned events.
6. FastAPI reads the database and relays events to WebSocket clients.

This path is deterministic and appropriate for tests. It is not an accuracy benchmark.

### Portable real-video path

1. `OpenCVSource` reads file/RTSP frames and reconnects after failures.
2. `UltralyticsDetector` or `OnnxYoloDetector` returns common `Detection` objects.
3. `BoxMOTAdapter` invokes a selected tracker.
4. All downstream behavior is shared with the local path.

### NVIDIA edge path

1. DeepStream handles RTSP decode, batching, TensorRT inference and GPU tracking.
2. `nvmsgconv`/`nvmsgbroker` publishes metadata to Kafka.
3. An edge adapter maps metadata into UrbanFlow's compact `camera_id`, timestamp and objects contract.
4. Analytics can run at the edge or centrally, depending on bandwidth and latency requirements.

The application avoids deprecated DeepStream Python metadata bindings. New target-specific code should use current Service Maker or native plugins.

## Data contracts

Every event has:

```json
{
  "schema_version": "1.0",
  "event_id": "uuid",
  "event_type": "traffic_metric",
  "camera_id": "camera-01",
  "occurred_at": "2026-08-04T12:00:00Z",
  "payload": {},
  "trace_id": null
}
```

Topics are versioned, for example `urbanflow.traffic-metrics.v1`. Breaking payload changes require a new topic or an explicit schema migration.

## State and failure behavior

- Each camera pipeline owns its source, tracker and trajectory state; a failed camera should not corrupt another camera's identities.
- The API and workers can run in one process for a demo or separate processes with Kafka in the platform profile.
- The process-local memory repository is the zero-dependency demo store. SQLite is the durable local profile; PostgreSQL/TimescaleDB is used for concurrent services and time-series retention.
- Snapshots are disposable derived artifacts, not the source of truth.
- The memory event bus provides at-most-process-lifetime delivery. Kafka provides durable replay but still requires idempotency for exactly-once-like effects.

## Scaling model

Scale by camera partitions, not by arbitrary frame-level fan-out. Tracking and trajectory state are sequential per camera. A production worker assignment should hash `camera_id` to a worker and use cooperative rebalancing with explicit tracker-state reset on reassignment.

## Security boundaries

- RTSP credentials exist only in runtime configuration or secret stores.
- API write endpoints require an API key in this reference implementation; a real deployment should use OIDC, role-based access and tenant/camera scopes.
- Operator snapshots are redacted before disk write.
- Enforcement/ANPR mode is a separate opt-in policy boundary.
- Control recommendations are tagged `simulation_only=true` throughout the schema and UI.
