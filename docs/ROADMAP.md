# Roadmap

## 0.1 — runnable engineering foundation

- [x] synthetic and OpenCV sources
- [x] detector/tracker interfaces
- [x] calibration, speed, queue and incident analytics
- [x] forecasting and max-pressure baselines
- [x] event bus, database, API, WebSocket and dashboard
- [x] privacy redaction and CVAT export
- [x] Docker Compose, monitoring, Helm and CI
- [x] experiment/evaluation entrypoints

## 0.2 — public-data benchmark release

- [ ] select and license public dataset
- [ ] CVAT annotations for detection, MOT, lanes, speed, queue and events
- [ ] detector fine-tuning and held-out mAP report
- [ ] ByteTrack/BoT-SORT/DeepOCSORT comparison
- [ ] domain-sliced operational report
- [ ] error gallery and model/data cards

## 0.3 — NVIDIA edge release

- [ ] ONNX parity tests
- [ ] TensorRT FP16/INT8 benchmark on named hardware
- [ ] DeepStream 9.1 Service Maker or native pipeline
- [ ] multi-stream saturation test
- [ ] edge-to-Kafka delivery and backpressure test
- [ ] target hardware deployment guide

## 0.4 — calibrated SUMO co-simulation

- [ ] map camera lanes to a public SUMO network
- [ ] calibrate demand from held-out counts
- [ ] integrate external controller collection
- [ ] perception-noise robustness study
- [ ] optional multi-agent controller benchmark after strong baselines
