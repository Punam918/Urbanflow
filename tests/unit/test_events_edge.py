from __future__ import annotations

import asyncio

import pytest

from urbanflow.edge.deepstream_bridge import DeepStreamMessageError, parse_deepstream_message
from urbanflow.events.bus import MemoryEventBus
from urbanflow.events.schemas import EventType, envelope_for


@pytest.mark.asyncio
async def test_memory_bus_publishes_to_active_subscriber() -> None:
    bus = MemoryEventBus()
    await bus.start()
    stream = bus.subscribe({EventType.ALERT})
    pending = asyncio.create_task(anext(stream))
    await asyncio.sleep(0)
    event = envelope_for(EventType.ALERT, "camera", {"title": "test"})
    await bus.publish(event)
    received = await asyncio.wait_for(pending, timeout=1)
    assert received.event_id == event.event_id
    await stream.aclose()
    await bus.close()


def test_deepstream_message_bridge_normalizes_bbox() -> None:
    camera_id, timestamp, detections = parse_deepstream_message(
        {
            "sensor_id": "camera-1",
            "timestamp": "2026-08-04T00:00:00Z",
            "objects": [
                {
                    "object_id": 42,
                    "bbox": [10, 20, 30, 40],
                    "bbox_format": "xywh",
                    "label": "car",
                    "class_id": 2,
                    "confidence": 0.93,
                }
            ],
        }
    )
    assert camera_id == "camera-1"
    assert timestamp.utcoffset() is not None
    assert detections[0].bbox.model_dump() == {"x1": 10.0, "y1": 20.0, "x2": 40.0, "y2": 60.0}
    assert detections[0].attributes["object_id"] == 42


def test_deepstream_bridge_rejects_missing_camera() -> None:
    with pytest.raises(DeepStreamMessageError):
        parse_deepstream_message({"objects": []})
