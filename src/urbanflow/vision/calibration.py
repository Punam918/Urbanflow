from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import yaml

from urbanflow.domain.models import CalibrationConfig, Point


@dataclass(frozen=True, slots=True)
class Homography:
    matrix: np.ndarray

    @classmethod
    def from_config(cls, config: CalibrationConfig) -> Homography:
        matrix = np.asarray(config.homography, dtype=np.float64)
        if abs(np.linalg.det(matrix)) < 1e-12:
            raise ValueError("homography matrix is singular")
        return cls(matrix=matrix)

    def image_to_world(self, point: Point) -> Point:
        source = np.asarray([point[0], point[1], 1.0], dtype=np.float64)
        mapped = self.matrix @ source
        if abs(mapped[2]) < 1e-12:
            raise ValueError("homogeneous coordinate is zero")
        return (float(mapped[0] / mapped[2]), float(mapped[1] / mapped[2]))

    def direction_to_world(self, origin: Point, direction: Point) -> Point:
        start = self.image_to_world(origin)
        end = self.image_to_world((origin[0] + direction[0], origin[1] + direction[1]))
        vector = np.asarray([end[0] - start[0], end[1] - start[1]], dtype=float)
        norm = float(np.linalg.norm(vector))
        if norm <= 1e-12:
            raise ValueError("direction collapses under homography")
        vector /= norm
        return (float(vector[0]), float(vector[1]))


def estimate_homography(image_points: list[Point], world_points: list[Point]) -> tuple[Homography, float]:
    if len(image_points) < 4 or len(image_points) != len(world_points):
        raise ValueError("at least four corresponding image/world points are required")
    source = np.asarray(image_points, dtype=np.float64)
    destination = np.asarray(world_points, dtype=np.float64)
    matrix, _ = cv2.findHomography(source, destination, method=0)
    if matrix is None:
        raise ValueError("homography estimation failed")
    homography = Homography(matrix=matrix)
    inverse = np.linalg.inv(matrix)
    reprojected_image = cv2.perspectiveTransform(
        destination.reshape(-1, 1, 2),
        inverse,
    ).reshape(-1, 2)
    error_px = float(np.mean(np.linalg.norm(reprojected_image - source, axis=1)))
    return homography, error_px


def write_calibration_yaml(
    output: str | Path,
    homography: Homography,
    reprojection_error: float,
) -> None:
    payload = {
        "homography": homography.matrix.tolist(),
        "unit": "meter",
        "source": "manual_correspondences",
        "reprojection_error_px": reprojection_error,
    }
    Path(output).write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
