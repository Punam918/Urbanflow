from __future__ import annotations

import cv2
import numpy as np

from urbanflow.domain.models import BBox, TrackedObject


def _blur_region(image: np.ndarray, bbox: BBox) -> None:
    height, width = image.shape[:2]
    clipped = bbox.clip(width, height)
    x1, y1, x2, y2 = map(int, (clipped.x1, clipped.y1, clipped.x2, clipped.y2))
    region = image[y1:y2, x1:x2]
    if region.size == 0:
        return
    kernel_x = max(3, (region.shape[1] // 7) * 2 + 1)
    kernel_y = max(3, (region.shape[0] // 7) * 2 + 1)
    image[y1:y2, x1:x2] = cv2.GaussianBlur(region, (kernel_x, kernel_y), 0)


class Redactor:
    def __init__(self, redact_people: bool = True, redact_plates: bool = True) -> None:
        self.redact_people = redact_people
        self.redact_plates = redact_plates

    def apply(self, image: np.ndarray, tracks: list[TrackedObject]) -> np.ndarray:
        output = image.copy()
        for track in tracks:
            if self.redact_people and track.label == "person":
                _blur_region(output, track.bbox)
            if self.redact_plates and track.label == "license_plate":
                _blur_region(output, track.bbox)
        return output
