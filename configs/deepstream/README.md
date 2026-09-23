# DeepStream edge profile

The portable Python application is the reference behavior and can run on CPU. This folder is the NVIDIA deployment profile for high stream counts.

The current NVIDIA repository consolidates sample applications, reference applications, Service Maker, YOLO/TensorRT tooling and observability under `NVIDIA/DeepStream`. The legacy `NVIDIA-AI-IOT/deepstream_reference_apps` repository is retained only as a pointer. Build new integrations against DeepStream 9.1 and Service Maker rather than the deprecated Python metadata bindings.

## Boundary

DeepStream owns decode, batching, TensorRT inference, tracking and Kafka publication. UrbanFlow owns camera configuration, analytics semantics, persistence, API, forecasting, review and control simulation. Edge metadata is normalized through `urbanflow.edge.deepstream_bridge`.

## Prepare a config

```bash
uv run python scripts/render_deepstream_config.py \
  --source-uri 'rtsp://user:password@camera/stream' \
  --engine-file /models/yolo11_traffic_fp16.engine \
  --labels-file /models/labels.txt
```

Run the rendered file with the `deepstream-app` binary from the target DeepStream installation. The exact container tag, CUDA/driver pairing, plugin paths and tracker configuration must be validated on the target dGPU or Jetson. This profile is intentionally not claimed as hardware-validated by the repository's CPU CI.

## Production hardening checklist

- Move RTSP credentials to a secret store; never commit them.
- Use one source block per camera or generate the file from the fleet config.
- Confirm timestamp provenance and NTP synchronization.
- Export the detector to ONNX, build FP16 and INT8 engines, and record calibration data lineage.
- Tune `nvstreammux`, inference interval, tracker resolution, reconnect behavior and broker buffering using measured p95 latency and loss rate.
- Add a dead-letter topic and monitor dropped frames, reconnects and Kafka delivery errors.
