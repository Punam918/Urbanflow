from __future__ import annotations

from collections import Counter
from datetime import datetime

import cv2
import numpy as np

from urbanflow.domain.models import Detection, DriftReport


def _distribution(labels: list[str]) -> dict[str, float]:
    if not labels:
        return {}
    counts = Counter(labels)
    total = float(sum(counts.values()))
    return {label: count / total for label, count in counts.items()}


def _jensen_shannon(a: dict[str, float], b: dict[str, float]) -> float:
    labels = set(a) | set(b)
    if not labels:
        return 0.0
    p = np.asarray([a.get(label, 0.0) for label in labels], dtype=float) + 1e-9
    q = np.asarray([b.get(label, 0.0) for label in labels], dtype=float) + 1e-9
    p /= p.sum()
    q /= q.sum()
    midpoint = (p + q) / 2.0
    divergence = 0.5 * np.sum(p * np.log(p / midpoint)) + 0.5 * np.sum(q * np.log(q / midpoint))
    return float(divergence)


def _psi(reference: np.ndarray, current: np.ndarray) -> float:
    reference = np.clip(reference, 1e-6, None)
    current = np.clip(current, 1e-6, None)
    return float(np.sum((current - reference) * np.log(current / reference)))


class DriftMonitor:
    def __init__(self, camera_id: str, warmup_reports: int = 10) -> None:
        self.camera_id = camera_id
        self.warmup_reports = warmup_reports
        self._reference_confidence: list[np.ndarray] = []
        self._reference_classes: list[dict[str, float]] = []

    def inspect(
        self,
        image: np.ndarray,
        detections: list[Detection],
        observed_at: datetime,
    ) -> DriftReport:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        brightness = float(gray.mean())
        blur_variance = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        dark_ratio = float(np.mean(gray < 25))
        bright_ratio = float(np.mean(gray > 240))
        confidences = np.asarray([detection.confidence for detection in detections], dtype=float)
        confidence_hist, _ = np.histogram(confidences, bins=10, range=(0.0, 1.0), density=False)
        confidence_dist = confidence_hist.astype(float) + 1e-6
        confidence_dist /= confidence_dist.sum()
        class_distribution = _distribution([detection.label for detection in detections])

        confidence_psi: float | None = None
        class_js: float | None = None
        if len(self._reference_confidence) < self.warmup_reports:
            self._reference_confidence.append(confidence_dist)
            self._reference_classes.append(class_distribution)
        else:
            reference_confidence = np.mean(self._reference_confidence, axis=0)
            reference_classes: dict[str, float] = {}
            labels = {label for item in self._reference_classes for label in item}
            for label in labels:
                reference_classes[label] = float(
                    np.mean([item.get(label, 0.0) for item in self._reference_classes])
                )
            confidence_psi = _psi(reference_confidence, confidence_dist)
            class_js = _jensen_shannon(reference_classes, class_distribution)

        reasons: list[str] = []
        if brightness < 35.0:
            reasons.append("scene_too_dark")
        if brightness > 220.0:
            reasons.append("scene_overexposed")
        if blur_variance < 35.0:
            reasons.append("camera_blur")
        if dark_ratio > 0.75:
            reasons.append("excessive_dark_pixels")
        if bright_ratio > 0.75:
            reasons.append("excessive_bright_pixels")
        if confidence_psi is not None and confidence_psi > 0.25:
            reasons.append("confidence_distribution_shift")
        if class_js is not None and class_js > 0.20:
            reasons.append("class_distribution_shift")
        return DriftReport(
            camera_id=self.camera_id,
            observed_at=observed_at,
            brightness_mean=brightness,
            blur_variance=blur_variance,
            dark_pixel_ratio=dark_ratio,
            bright_pixel_ratio=bright_ratio,
            mean_confidence=float(confidences.mean()) if confidences.size else None,
            class_distribution=class_distribution,
            confidence_psi=confidence_psi,
            class_js_divergence=class_js,
            degraded=bool(reasons),
            reasons=reasons,
        )
