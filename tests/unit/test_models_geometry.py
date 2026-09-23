from __future__ import annotations

import pytest

from urbanflow.analytics.geometry import point_in_polygon, polygon_area
from urbanflow.domain.models import BBox


def test_bbox_iou_and_clip() -> None:
    first = BBox(x1=0, y1=0, x2=10, y2=10)
    second = BBox(x1=5, y1=5, x2=15, y2=15)
    assert first.iou(second) == pytest.approx(25 / 175)
    clipped = second.clip(width=12, height=8)
    assert clipped.model_dump() == {"x1": 5.0, "y1": 5.0, "x2": 12.0, "y2": 8.0}


def test_bbox_rejects_invalid_extent() -> None:
    with pytest.raises(ValueError):
        BBox(x1=2, y1=0, x2=2, y2=5)


def test_point_in_polygon_includes_boundary() -> None:
    polygon = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
    assert point_in_polygon((5.0, 5.0), polygon)
    assert point_in_polygon((0.0, 4.0), polygon)
    assert not point_in_polygon((11.0, 5.0), polygon)
    assert polygon_area(polygon) == pytest.approx(100.0)
