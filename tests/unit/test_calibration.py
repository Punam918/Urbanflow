from __future__ import annotations

import pytest

from urbanflow.domain.models import CalibrationConfig
from urbanflow.vision.calibration import Homography, estimate_homography


def test_estimate_identity_homography() -> None:
    points = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0), (5.0, 4.0)]
    homography, error = estimate_homography(points, points)
    assert error < 1e-8
    assert homography.image_to_world((3.0, 7.0)) == pytest.approx((3.0, 7.0), abs=1e-7)


def test_singular_homography_is_rejected() -> None:
    config = CalibrationConfig(homography=[[1, 0, 0], [0, 0, 0], [0, 0, 1]])
    with pytest.raises(ValueError, match="singular"):
        Homography.from_config(config)
