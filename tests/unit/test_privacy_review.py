from __future__ import annotations

import zipfile
from datetime import UTC, datetime
from pathlib import Path

import cv2
import numpy as np

from urbanflow.domain.models import BBox, ReviewItem, TrackedObject
from urbanflow.privacy.anpr import PlateHasher
from urbanflow.privacy.redaction import Redactor
from urbanflow.review.cvat import export_cvat_image_task


def test_plate_hasher_normalizes_without_storing_plaintext() -> None:
    hasher = PlateHasher("unit-test-secret")
    assert hasher.tokenize("B-AB 123") == hasher.tokenize("bab123")
    assert "BAB123" not in hasher.tokenize("B-AB 123")


def test_redactor_changes_person_region() -> None:
    rng = np.random.default_rng(7)
    image = rng.integers(0, 255, size=(80, 80, 3), dtype=np.uint8)
    bbox = BBox(x1=20, y1=20, x2=60, y2=70)
    track = TrackedObject(
        track_id=1,
        bbox=bbox,
        label="person",
        class_id=0,
        confidence=0.9,
        image_position=bbox.bottom_center,
    )
    redacted = Redactor().apply(image, [track])
    assert not np.array_equal(redacted[20:70, 20:60], image[20:70, 20:60])
    assert np.array_equal(redacted[:10, :10], image[:10, :10])


def test_cvat_export_contains_image_and_annotation(tmp_path: Path) -> None:
    image_path = tmp_path / "review.jpg"
    cv2.imwrite(str(image_path), np.zeros((40, 60, 3), dtype=np.uint8))
    item = ReviewItem(
        camera_id="camera",
        created_at=datetime.now(UTC),
        reason="low_confidence_detection",
        image_path=str(image_path),
        annotation={
            "label": "car",
            "bbox": {"x1": 2, "y1": 3, "x2": 20, "y2": 25},
        },
        confidence=0.4,
    )
    output = export_cvat_image_task([item], tmp_path / "review.zip")
    with zipfile.ZipFile(output) as archive:
        assert "annotations.xml" in archive.namelist()
        assert "images/review.jpg" in archive.namelist()
        assert b'label="car"' in archive.read("annotations.xml")
