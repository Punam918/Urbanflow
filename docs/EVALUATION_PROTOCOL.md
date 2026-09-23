# Evaluation protocol

## Metric ownership

- Detection metrics are computed from image/frame annotations.
- Tracking metrics are computed with TrackEval-compatible MOT files.
- Operational metrics are computed from separate lane/speed/queue annotations.
- Incident metrics are interval-level, not frame-level classification accuracy.
- Platform metrics are measured from capture timestamp to emitted event and include decode, inference, analytics and serialization.

## Statistical reporting

For independent sequences or simulation seeds, report mean and bootstrap 95% confidence intervals. Do not bootstrap individual adjacent video frames as if they were independent. When comparing two controllers, bootstrap paired per-seed differences.

For model-selection experiments, preserve an untouched test set. Correct or at least disclose multiple comparisons when many model/threshold combinations are tried.

## Acceptance criteria for a portfolio release

These are engineering gates, not universal product requirements:

- no critical test failures;
- no invalid/missing citations in the benchmark report;
- detector and tracker results reported on held-out data;
- speed and queue error measured against independent ground truth;
- p95 end-to-end latency and FPS reported with named hardware;
- privacy redaction tested on representative people/plate cases;
- control experiments use at least 20 declared seeds;
- limitations and the strongest observed failure case are visible in the README/demo.

## Error analysis template

For every major metric, sample and categorize false positives/negatives:

- detector miss, duplicate or class confusion;
- tracker ID switch, fragmentation or stale track;
- calibration error or object-ground contact ambiguity;
- lane polygon error;
- occlusion/camera angle;
- temporal threshold error;
- annotation ambiguity;
- system latency/backpressure.

Include examples where the system abstained or routed to review. Do not show only successful frames.
