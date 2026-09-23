# Experiment plan

## Reproducibility rules

Each run receives a unique directory containing:

```text
artifacts/experiments/<experiment>/<timestamp>-<git-sha>/
├── config.yaml
├── environment.json
├── metrics.json
├── per_sequence.csv
├── failures.jsonl
├── plots/
└── report.md
```

Record the git commit, dirty-tree state, Python/package lock, dataset hash, model hash, random seeds, host, GPU, driver, CUDA, TensorRT, power mode and full command. Never overwrite a completed run. Completed JSON reports can be logged with `scripts/log_mlflow_run.py`; the adapter records the report SHA-256, finite aggregate metrics, configs and tags without making MLflow mandatory for the core runtime.

## Data splits

Split by camera and time block rather than random frame. Adjacent frames leak almost identical content. Keep a final held-out test set inaccessible during threshold tuning. Publish results by:

- camera;
- day, night and rain;
- resolution/compression tier;
- traffic density;
- object class and size;
- occlusion level.

## E1 — detector

**Question:** which detector/size provides the best accuracy-latency trade-off on the target camera distribution?

Independent variables: architecture, input size, confidence threshold, precision, domain augmentation.

Primary metrics: COCO mAP50–95 and recall. Secondary: small-object AP, p50/p95 latency, memory and calibration error.

Protocol: train with three seeds; select on validation; evaluate the locked model once on test. Include per-domain metrics and confidence reliability.

## E2 — tracker

**Question:** do appearance-aware methods reduce identity fragmentation enough to justify their compute cost?

Compare: IoU baseline, ByteTrack, BoT-SORT and DeepOCSORT. Cache detections and use identical detector output. Tune tracker parameters only on the tracking-validation split.

Metrics: HOTA, IDF1, MOTA, DetA, AssA, ID switches, fragments, mostly tracked/lost and FPS. Include crowded/occluded slices.

## E3 — speed

Ground truth should come from a measured road segment with synchronized entry/exit timestamps, radar or another defensible instrument. Do not label speed from the same homography that is under evaluation.

Compare calibration point sets, tracking smoothers and temporal windows. Report MAE, median absolute error, 95th percentile error and signed bias in km/h.

## E4 — queue

Define a queue as consecutive vehicles in a lane ROI below the stopped-speed threshold with gaps below a configured maximum. Human annotation records queue endpoint and vehicle count at fixed intervals.

Report queue-length MAE, count MAE, underestimation rate at long queues and performance by occlusion/domain.

## E5 — incidents

Use temporal event matching: a predicted event matches a ground-truth interval when type and camera agree and overlap exceeds the protocol threshold. Report event precision/recall/F1 and detection delay. Count repeated alerts for one event as duplicates.

## E6 — domain robustness

Evaluate untouched test clips after synthetic corruptions and real domain slices. Corruptions include blur, darkness, rain overlay, bitrate reduction, frame loss and camera vibration. Report worst-group performance and change from the clean baseline.

## E7 — edge optimization

Benchmark after warm-up with fixed resolution, batch, stream count and decoder mode. Measure end-to-end capture-to-event latency, not only model kernel time. Test 1, 2, 4, 8 and saturation stream counts where hardware permits.

Configurations:

1. PyTorch FP32;
2. PyTorch FP16;
3. ONNX Runtime CPU/GPU;
4. TensorRT FP16;
5. TensorRT INT8 with a documented calibration set;
6. DeepStream pipeline.

Report output parity, throughput, p50/p95/p99 latency, memory per stream, power and dropped-frame rate.

## E8 — forecasting

Use walk-forward validation. Baselines: last value, seasonal value, EWMA trend and ridge autoregression. Evaluate 5, 10 and 15-minute horizons with MAE and congestion-category F1. Report errors by incident/non-incident periods.

## E9 — traffic control

First validate in the repository's stochastic queue simulator, then in SUMO. Run a pre-declared seed set and demand scenarios. Compare fixed timing, max-pressure and external controllers under perfect and degraded perception.

Metrics: mean queue, 95th percentile queue, total delay, throughput, number of phase changes, starvation violations and spillback proxy. Report confidence intervals and each seed, not only the mean.
