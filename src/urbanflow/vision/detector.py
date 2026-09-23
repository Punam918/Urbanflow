from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from typing import Any

import cv2
import numpy as np

from urbanflow.domain.frame import FramePacket
from urbanflow.domain.models import BBox, Detection, DetectorConfig


class Detector(ABC):
    @abstractmethod
    async def detect(self, frame: FramePacket) -> list[Detection]:
        """Return detections for a frame."""


class SyntheticTruthDetector(Detector):
    def __init__(self, config: DetectorConfig, seed: int = 11) -> None:
        self.config = config
        self._rng = np.random.default_rng(seed)

    async def detect(self, frame: FramePacket) -> list[Detection]:
        raw = frame.metadata.get("truth_detections", [])
        height, width = frame.image.shape[:2]
        detections: list[Detection] = []
        for item in raw:
            if self._rng.random() < self.config.synthetic_miss_rate:
                continue
            box = item["bbox"]
            noise = self._rng.normal(0.0, self.config.synthetic_position_noise_px, 4)
            x1, y1, x2, y2 = (
                float(box["x1"] + noise[0]),
                float(box["y1"] + noise[1]),
                float(box["x2"] + noise[2]),
                float(box["y2"] + noise[3]),
            )
            x1 = min(max(x1, 0.0), width - 2.0)
            y1 = min(max(y1, 0.0), height - 2.0)
            x2 = min(max(x2, x1 + 1.0), float(width))
            y2 = min(max(y2, y1 + 1.0), float(height))
            detections.append(
                Detection(
                    bbox=BBox(x1=x1, y1=y1, x2=x2, y2=y2),
                    label=str(item["label"]),
                    class_id=int(item["class_id"]),
                    confidence=float(self._rng.uniform(0.82, 0.99)),
                    attributes={
                        "truth_id": item.get("truth_id"),
                        "special": item.get("special"),
                    },
                )
            )
        return detections


class UltralyticsDetector(Detector):
    def __init__(self, config: DetectorConfig) -> None:
        try:
            from ultralytics import YOLO
        except ImportError as exc:
            raise RuntimeError(
                "Ultralytics backend requires `uv sync --extra ml` or `pip install ultralytics`."
            ) from exc
        self.config = config
        self._model = YOLO(config.model)

    def _predict(self, image: np.ndarray) -> list[Detection]:
        results = self._model.predict(
            source=image,
            conf=self.config.confidence,
            iou=self.config.iou,
            imgsz=self.config.image_size,
            device=self.config.device,
            classes=self.config.classes,
            verbose=False,
        )
        detections: list[Detection] = []
        if not results:
            return detections
        result = results[0]
        if result.boxes is None:
            return detections
        xyxy = result.boxes.xyxy.detach().cpu().numpy()
        conf = result.boxes.conf.detach().cpu().numpy()
        classes = result.boxes.cls.detach().cpu().numpy().astype(int)
        names: dict[int, str] = result.names
        for box, score, class_id in zip(xyxy, conf, classes, strict=True):
            label = self.config.class_names.get(int(class_id), names.get(int(class_id), "other"))
            detections.append(
                Detection(
                    bbox=BBox(x1=float(box[0]), y1=float(box[1]), x2=float(box[2]), y2=float(box[3])),
                    label=label,
                    class_id=int(class_id),
                    confidence=float(score),
                )
            )
        return detections

    async def detect(self, frame: FramePacket) -> list[Detection]:
        return await asyncio.to_thread(self._predict, frame.image)


class OnnxYoloDetector(Detector):
    """ONNX Runtime adapter for common Ultralytics-style YOLO exports."""

    def __init__(self, config: DetectorConfig) -> None:
        try:
            import onnxruntime as ort
        except ImportError as exc:
            raise RuntimeError(
                "ONNX backend requires `uv sync --extra edge` or `pip install onnxruntime`."
            ) from exc
        self.config = config
        providers = ["CPUExecutionProvider"]
        if config.device not in {"cpu", "CPU"} and "CUDAExecutionProvider" in ort.get_available_providers():
            providers.insert(0, "CUDAExecutionProvider")
        self._session = ort.InferenceSession(config.model, providers=providers)
        self._input_name = self._session.get_inputs()[0].name

    def _letterbox(self, image: np.ndarray) -> tuple[np.ndarray, float, tuple[float, float]]:
        height, width = image.shape[:2]
        size = self.config.image_size
        scale = min(size / width, size / height)
        new_width, new_height = int(round(width * scale)), int(round(height * scale))
        resized = cv2.resize(image, (new_width, new_height), interpolation=cv2.INTER_LINEAR)
        pad_x = (size - new_width) / 2.0
        pad_y = (size - new_height) / 2.0
        left, right = int(round(pad_x - 0.1)), int(round(pad_x + 0.1))
        top, bottom = int(round(pad_y - 0.1)), int(round(pad_y + 0.1))
        padded = cv2.copyMakeBorder(
            resized,
            top,
            bottom,
            left,
            right,
            cv2.BORDER_CONSTANT,
            value=(114, 114, 114),
        )
        blob = cv2.dnn.blobFromImage(padded, 1.0 / 255.0, (size, size), swapRB=True, crop=False)
        return blob.astype(np.float32), scale, (pad_x, pad_y)

    def _predict(self, image: np.ndarray) -> list[Detection]:
        blob, scale, (pad_x, pad_y) = self._letterbox(image)
        output = self._session.run(None, {self._input_name: blob})[0]
        rows = np.squeeze(output)
        if rows.ndim != 2:
            raise RuntimeError(f"Unsupported ONNX output shape: {output.shape}")
        if rows.shape[0] < rows.shape[1] and rows.shape[0] <= 256:
            rows = rows.T

        candidate_boxes: list[list[float]] = []
        candidate_scores: list[float] = []
        candidate_classes: list[int] = []
        if rows.shape[1] == 6:
            for x1, y1, x2, y2, score, class_id in rows:
                if score < self.config.confidence:
                    continue
                candidate_boxes.append([float(x1), float(y1), float(x2 - x1), float(y2 - y1)])
                candidate_scores.append(float(score))
                candidate_classes.append(int(class_id))
        else:
            for row in rows:
                class_scores = row[4:]
                class_id = int(np.argmax(class_scores))
                score = float(class_scores[class_id])
                if score < self.config.confidence or class_id not in self.config.classes:
                    continue
                cx, cy, width, height = map(float, row[:4])
                candidate_boxes.append([cx - width / 2.0, cy - height / 2.0, width, height])
                candidate_scores.append(score)
                candidate_classes.append(class_id)

        indices = cv2.dnn.NMSBoxes(
            candidate_boxes,
            candidate_scores,
            self.config.confidence,
            self.config.iou,
        )
        detections: list[Detection] = []
        image_height, image_width = image.shape[:2]
        for index in np.array(indices).reshape(-1) if len(indices) else []:
            x, y, width, height = candidate_boxes[int(index)]
            x1 = (x - pad_x) / scale
            y1 = (y - pad_y) / scale
            x2 = (x + width - pad_x) / scale
            y2 = (y + height - pad_y) / scale
            clipped_x1 = max(0.0, min(x1, image_width - 2.0))
            clipped_y1 = max(0.0, min(y1, image_height - 2.0))
            bbox = BBox(
                x1=clipped_x1,
                y1=clipped_y1,
                x2=max(clipped_x1 + 1.0, min(x2, float(image_width))),
                y2=max(clipped_y1 + 1.0, min(y2, float(image_height))),
            )
            class_id = candidate_classes[int(index)]
            detections.append(
                Detection(
                    bbox=bbox,
                    label=self.config.class_names.get(class_id, "other"),
                    class_id=class_id,
                    confidence=candidate_scores[int(index)],
                )
            )
        return detections

    async def detect(self, frame: FramePacket) -> list[Detection]:
        return await asyncio.to_thread(self._predict, frame.image)


def create_detector(config: DetectorConfig) -> Detector:
    backend = config.backend.lower()
    if backend in {"synthetic", "truth", "mock"}:
        return SyntheticTruthDetector(config)
    if backend in {"ultralytics", "yolo"}:
        return UltralyticsDetector(config)
    if backend in {"onnx", "onnxruntime"}:
        return OnnxYoloDetector(config)
    raise ValueError(f"Unknown detector backend: {config.backend}")
