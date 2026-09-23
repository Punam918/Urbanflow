from __future__ import annotations

from math import hypot

from urbanflow.domain.models import Point, Polygon


def point_in_polygon(point: Point, polygon: Polygon) -> bool:
    """Ray-casting point-in-polygon with boundary-inclusive behavior."""
    x, y = point
    inside = False
    count = len(polygon)
    if count < 3:
        return False
    j = count - 1
    for i in range(count):
        xi, yi = polygon[i]
        xj, yj = polygon[j]
        cross = (x - xi) * (yj - yi) - (y - yi) * (xj - xi)
        if abs(cross) < 1e-9 and min(xi, xj) - 1e-9 <= x <= max(xi, xj) + 1e-9 and min(
            yi, yj
        ) - 1e-9 <= y <= max(yi, yj) + 1e-9:
            return True
        intersects = (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi
        if intersects:
            inside = not inside
        j = i
    return inside


def polygon_area(polygon: Polygon) -> float:
    if len(polygon) < 3:
        return 0.0
    total = 0.0
    for index, (x1, y1) in enumerate(polygon):
        x2, y2 = polygon[(index + 1) % len(polygon)]
        total += x1 * y2 - x2 * y1
    return abs(total) / 2.0


def normalize(vector: Point) -> Point:
    norm = hypot(vector[0], vector[1])
    if norm <= 1e-12:
        return (0.0, 0.0)
    return (vector[0] / norm, vector[1] / norm)


def dot(a: Point, b: Point) -> float:
    return a[0] * b[0] + a[1] * b[1]


def subtract(a: Point, b: Point) -> Point:
    return (a[0] - b[0], a[1] - b[1])


def add(a: Point, b: Point) -> Point:
    return (a[0] + b[0], a[1] + b[1])


def scale(vector: Point, factor: float) -> Point:
    return (vector[0] * factor, vector[1] * factor)
