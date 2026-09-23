# Deployment

## Local

Use the process-local memory repository and in-memory event bus:

```bash
uv run urbanflow serve --demo
```

For durable local storage, install the platform extra and use SQLite:

```bash
uv sync --extra dev --extra platform
URBANFLOW_DATABASE_URL=sqlite+aiosqlite:///./artifacts/urbanflow.db \
  uv run urbanflow serve --demo
```

## Docker Compose

The compose stack separates API and worker processes and introduces durable messaging/storage. Change all demonstration passwords before exposing any port. In a realistic environment, remove direct database/Kafka host publishing and place services on private networks.

## Kubernetes

The Helm chart deploys API and worker workloads only. It assumes externally managed PostgreSQL/TimescaleDB, Kafka/Redpanda, secrets, ingress, object storage and monitoring.

```bash
kubectl create secret generic urbanflow-secrets \
  --from-literal=database-url='postgresql+asyncpg://urbanflow:...@postgres/urbanflow'
helm upgrade --install urbanflow infra/helm/urbanflow \
  --set image.repository=ghcr.io/your-user/urbanflow-ai \
  --set image.tag=<git-sha>
```

Use a camera-aware worker scheduler or one deployment per camera group. Tracking state is not stateless and should not be duplicated across replicas for the same camera.

## GPU workers

Run DeepStream/TensorRT workers as a separate deployment with NVIDIA GPU Operator resources. Pin node labels, driver/runtime versions and model-engine artifacts. Do not mount a TensorRT engine built on an incompatible runtime/hardware profile.

## Readiness and shutdown

The API checks database connectivity. Workers handle cancellation and close sources/writers. A production deployment should add a camera-specific heartbeat, Kafka lag readiness, broker delivery metrics and a graceful drain that stops assigning new cameras before pod termination.
