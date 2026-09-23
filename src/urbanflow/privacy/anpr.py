from __future__ import annotations

import asyncio
import hashlib
import hmac
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass

import cv2
import numpy as np

from urbanflow.domain.models import BBox


@dataclass(frozen=True, slots=True)
class ANPRResult:
    plate_token: str
    confidence: float
    normalized_length: int


class PlateHasher:
    def __init__(self, secret: str) -> None:
        self.secret = secret.encode("utf-8")

    def tokenize(self, plate_text: str) -> str:
        normalized = re.sub(r"[^A-Z0-9]", "", plate_text.upper())
        digest = hmac.new(self.secret, normalized.encode("utf-8"), hashlib.sha256).hexdigest()
        return f"plate_hmac_v1:{digest}"


class ANPRService(ABC):
    @abstractmethod
    async def recognize(self, image: np.ndarray, plate_bbox: BBox) -> ANPRResult | None:
        """Recognize one pre-detected plate crop."""


class NullANPRService(ANPRService):
    async def recognize(self, image: np.ndarray, plate_bbox: BBox) -> ANPRResult | None:
        return None


class TesseractANPRService(ANPRService):
    """Optional reference adapter. A trained plate detector is still required upstream."""

    def __init__(self, secret: str) -> None:
        try:
            import pytesseract
        except ImportError as exc:
            raise RuntimeError("Install pytesseract and the system Tesseract binary for this adapter") from exc
        self._pytesseract = pytesseract
        self._hasher = PlateHasher(secret)

    def _recognize_sync(self, image: np.ndarray, plate_bbox: BBox) -> ANPRResult | None:
        height, width = image.shape[:2]
        clipped = plate_bbox.clip(width, height)
        x1, y1, x2, y2 = map(int, (clipped.x1, clipped.y1, clipped.x2, clipped.y2))
        crop = image[y1:y2, x1:x2]
        if crop.size == 0:
            return None
        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        gray = cv2.resize(gray, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
        text = self._pytesseract.image_to_string(gray, config="--psm 7")
        normalized = re.sub(r"[^A-Z0-9]", "", text.upper())
        if len(normalized) < 4:
            return None
        return ANPRResult(
            plate_token=self._hasher.tokenize(normalized),
            confidence=0.5,
            normalized_length=len(normalized),
        )

    async def recognize(self, image: np.ndarray, plate_bbox: BBox) -> ANPRResult | None:
        return await asyncio.to_thread(self._recognize_sync, image, plate_bbox)


def create_anpr_service(
    *,
    enabled: bool,
    enforcement_mode: bool,
    backend: str,
    secret: str,
) -> ANPRService | None:
    """Create an opt-in ANPR service without weakening the default privacy boundary."""
    if not enabled or not enforcement_mode or backend == "disabled":
        return None
    if backend == "tesseract":
        return TesseractANPRService(secret)
    raise ValueError(f"Unknown ANPR backend: {backend}")
