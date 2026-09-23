from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from urbanflow.domain.models import BBox, Detection


class DeepStreamMessageError(ValueError):
    """Raised when a DeepStream metadata message violates the bridge contract."""


def parse_deepstream_message(payload: bytes | str | dict[str, Any]) -> tuple[str, datetime, list[Detection]]:
    """Normalize NVIDIA message-converter JSON into UrbanFlow detections.

    The function deliberately accepts a small, documented envelope rather than coupling
    the application core to one DeepStream Python binding. A custom msg2p/new-api payload
    adapter can map into this contract at the edge.
    """
    if isinstance(payload, bytes):
        payload = payload.decode("utf-8")
    if isinstance(payload, str):
        try:
            document = json.loads(payload)
        except json.JSONDecodeError as exc:
            raise DeepStreamMessageError("payload is not valid JSON") from exc
    else:
        document = payload

    camera_id = str(document.get("camera_id") or document.get("sensor_id") or "")
    if not camera_id:
        raise DeepStreamMessageError("camera_id or sensor_id is required")

    timestamp_raw = document.get("timestamp") or document.get("@timestamp")
    if timestamp_raw:
        timestamp = datetime.fromisoformat(str(timestamp_raw).replace("Z", "+00:00"))
    else:
        timestamp = datetime.now(UTC)
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=UTC)

    raw_objects = document.get("objects", [])
    if not isinstance(raw_objects, list):
        raise DeepStreamMessageError("objects must be a list")

    detections: list[Detection] = []
    for index, raw in enumerate(raw_objects):
        if not isinstance(raw, dict):
            raise DeepStreamMessageError(f"object {index} must be an object")
        box = raw.get("bbox") or raw.get("rect")
        if isinstance(box, list) and len(box) == 4:
            x1, y1, third, fourth = (float(value) for value in box)
            bbox_format = str(raw.get("bbox_format", "xywh"))
            if bbox_format == "xyxy":
                x2, y2 = third, fourth
            else:
                x2, y2 = x1 + third, y1 + fourth
        elif isinstance(box, dict):
            x1 = float(box.get("x1", box.get("left", 0.0)))
            y1 = float(box.get("y1", box.get("top", 0.0)))
            x2 = float(box.get("x2", x1 + float(box.get("width", 0.0))))
            y2 = float(box.get("y2", y1 + float(box.get("height", 0.0))))
        else:
            raise DeepStreamMessageError(f"object {index} has no supported bbox")

        label = str(raw.get("label") or raw.get("class") or "other")
        detections.append(
            Detection(
                bbox=BBox(x1=x1, y1=y1, x2=x2, y2=y2),
                label=label,
                class_id=int(raw.get("class_id", -1)),
                confidence=float(raw.get("confidence", 1.0)),
                attributes={
                    "source": "deepstream",
                    "object_id": raw.get("object_id"),
                    **dict(raw.get("attributes", {})),
                },
            )
        )
    return camera_id, timestamp, detections
