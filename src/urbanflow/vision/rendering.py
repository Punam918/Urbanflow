from __future__ import annotations

import cv2
import numpy as np

from urbanflow.domain.models import Alert, CameraConfig, TrackedObject


def _poly(points: list[tuple[float, float]]) -> np.ndarray:
    return np.asarray(points, dtype=np.int32).reshape((-1, 1, 2))


def _draw_text_box(
    image: np.ndarray,
    text: str,
    origin: tuple[int, int],
    foreground: tuple[int, int, int],
    background: tuple[int, int, int] = (13, 22, 35),
    scale: float = 0.42,
) -> None:
    height, width = image.shape[:2]
    thickness = 1
    (text_width, text_height), baseline = cv2.getTextSize(
        text,
        cv2.FONT_HERSHEY_SIMPLEX,
        scale,
        thickness,
    )
    x = min(max(origin[0], 0), max(width - text_width - 8, 0))
    y = min(max(origin[1], text_height + 6), max(height - baseline - 3, text_height + 6))
    cv2.rectangle(
        image,
        (x, y - text_height - 6),
        (x + text_width + 8, y + baseline + 3),
        background,
        -1,
    )
    cv2.putText(
        image,
        text,
        (x + 4, y - 2),
        cv2.FONT_HERSHEY_SIMPLEX,
        scale,
        foreground,
        thickness,
        cv2.LINE_AA,
    )


def render_overlay(
    image: np.ndarray,
    camera: CameraConfig,
    tracks: list[TrackedObject],
    alerts: list[Alert] | None = None,
) -> np.ndarray:
    output = image.copy()
    geometry = output.copy()
    for lane in camera.lanes:
        cv2.polylines(geometry, [_poly(lane.polygon)], True, (68, 188, 96), 2)
        cv2.polylines(geometry, [_poly(lane.queue_zone)], True, (52, 174, 224), 1)
        stop_midpoint = (
            int((lane.stop_line[0][0] + lane.stop_line[1][0]) / 2),
            int((lane.stop_line[0][1] + lane.stop_line[1][1]) / 2),
        )
        cv2.circle(geometry, stop_midpoint, 4, (52, 174, 224), -1)
    for zone in camera.conflict_zones:
        cv2.polylines(geometry, [_poly(zone.polygon)], True, (0, 145, 255), 2)
    cv2.addWeighted(geometry, 0.70, output, 0.30, 0.0, output)

    for lane in camera.lanes:
        stop_midpoint = (
            int((lane.stop_line[0][0] + lane.stop_line[1][0]) / 2),
            int((lane.stop_line[0][1] + lane.stop_line[1][1]) / 2),
        )
        _draw_text_box(
            output,
            lane.id,
            (stop_midpoint[0] + 7, stop_midpoint[1] - 8),
            (190, 240, 200),
            scale=0.36,
        )

    alert_track_ids = {track_id for alert in alerts or [] for track_id in alert.track_ids}
    class_colors = {
        "person": (55, 190, 245),
        "bicycle": (245, 182, 70),
        "bus": (100, 210, 230),
        "truck": (190, 120, 240),
    }
    for track in tracks:
        x1, y1, x2, y2 = map(int, (track.bbox.x1, track.bbox.y1, track.bbox.x2, track.bbox.y2))
        color = (
            (35, 75, 255)
            if track.track_id in alert_track_ids
            else class_colors.get(track.label, (82, 220, 112))
        )
        cv2.rectangle(output, (x1, y1), (x2, y2), color, 2)
        speed = "--" if track.speed_kph is None else f"{track.speed_kph:.0f} km/h"
        label = f"#{track.track_id} {track.label[:3]} {speed}"
        label_y = y1 - 5 if y1 > 28 else y2 + 20
        _draw_text_box(output, label, (x1, label_y), color)
    return output
