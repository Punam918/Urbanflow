# 3-minute demo script

**0:00–0:20 — problem and architecture**

Show the architecture diagram. State that the project turns multi-camera perception into measurable operations and simulation-only decisions; it is not a car-counting notebook.

**0:20–0:55 — live dashboard**

Start `urbanflow serve --demo --config configs/cameras/synthetic_fleet.yaml`. Show two camera locations, the privacy-redacted stream, active tracks, speed, occupancy and queue. Explain that the synthetic backend is deterministic for demonstration and tests.

**0:55–1:25 — incidents and review**

Wait for the scripted stopped vehicle and wrong-way event. Open the alert feed and show the stored evidence/review endpoint. Export pending items to a CVAT image task. Mention event precision/recall, not screenshots, as the release metric.

**1:25–1:55 — forecasting and signal advisory**

Show 5/10/15-minute forecasts and the max-pressure recommendation. Emphasize `SIMULATION ONLY`. Open the multi-seed control report and compare confidence intervals rather than one run.

**1:55–2:25 — experiment rigor**

Show the tracker config and frozen-detection experiment. Explain HOTA, IDF1, speed MAE, queue MAE, p95 latency and day/night/rain slices. Open one failure example.

**2:25–2:50 — deployment**

Show Docker Compose services, Prometheus/Grafana and the DeepStream 9.1 profile. Explain the portable/edge boundary and target-specific TensorRT benchmarking.

**2:50–3:00 — limitations**

State the strongest current limitation honestly: synthetic functional validation is complete, while any real-world accuracy claim requires the public annotated dataset and hardware reports listed in the release checklist.
