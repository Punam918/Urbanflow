# Data and model cards

Use this file as a release checklist. Replace every placeholder before publishing measured results.

## Dataset card

- **Name/version:**
- **Source and license:**
- **Collection dates and locations:**
- **Camera count, resolution and FPS:**
- **Duration and frame count:**
- **Classes and annotation schema:**
- **Train/validation/test split unit:** camera/time block
- **Domain distribution:** day/night/rain/compression/density
- **Known gaps:**
- **Privacy review and redaction:**
- **Dataset hash and storage location:**

The synthetic source is generated code and is suitable for functional testing only. It is not evidence of real-world model accuracy.

## Detector model card

- **Architecture and upstream checkpoint:**
- **Training code/config commit:**
- **Input shape and preprocessing:**
- **Training data and augmentation:**
- **Validation selection metric:**
- **Held-out results by class/domain:**
- **Latency hardware/profile:**
- **ONNX/TensorRT parity checks:**
- **Known failure modes:**
- **License:**

## ReID/tracker card

- **Tracker and version:**
- **ReID model, training domain and license:**
- **Tuned parameters and validation split:**
- **HOTA/IDF1/MOTA by domain:**
- **Identity-related privacy impact:**
- **Cross-camera matching policy and TTL:**
- **Known failure modes:**

## Forecast model card

- **Prediction target and horizon:**
- **Feature availability time:**
- **Walk-forward folds:**
- **Baselines:**
- **MAE by horizon/domain:**
- **Retraining/drift trigger:**
- **Decision impact:** advisory only
