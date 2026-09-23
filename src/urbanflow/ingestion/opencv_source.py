from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path

import cv2

from urbanflow.domain.frame import FramePacket
from urbanflow.ingestion.base import VideoSource

logger = logging.getLogger(__name__)


class OpenCVSource(VideoSource):
    """OpenCV source with file looping and bounded RTSP reconnect backoff."""

    def __init__(
        self,
        camera_id: str,
        uri: str,
        fps_hint: float = 15.0,
        loop: bool = False,
        reconnect_max_s: float = 30.0,
    ) -> None:
        self.camera_id = camera_id
        self.uri = uri
        self.fps_hint = fps_hint
        self.loop = loop
        self.reconnect_max_s = reconnect_max_s
        self._capture: cv2.VideoCapture | None = None
        self._closed = False
        self._frame_index = 0

    def _source_value(self) -> str | int:
        return int(self.uri) if self.uri.isdigit() else self.uri

    def _open(self) -> bool:
        self._release()
        capture = cv2.VideoCapture(self._source_value())
        if self.uri.startswith("rtsp://"):
            capture.set(cv2.CAP_PROP_BUFFERSIZE, 2)
        self._capture = capture
        return capture.isOpened()

    def _release(self) -> None:
        if self._capture is not None:
            self._capture.release()
            self._capture = None

    def _read(self) -> tuple[bool, object, float | None]:
        if self._capture is None:
            return False, None, None
        ok, frame = self._capture.read()
        source_ms = self._capture.get(cv2.CAP_PROP_POS_MSEC) if ok else 0.0
        return ok, frame, source_ms / 1000.0 if source_ms > 0 else None

    async def _iter_frames(self) -> AsyncIterator[FramePacket]:
        reconnect_s = 1.0
        while not self._closed:
            if self._capture is None or not self._capture.isOpened():
                opened = await asyncio.to_thread(self._open)
                if not opened:
                    logger.warning("Unable to open source for camera %s", self.camera_id)
                    await asyncio.sleep(reconnect_s)
                    reconnect_s = min(reconnect_s * 2.0, self.reconnect_max_s)
                    continue
                reconnect_s = 1.0

            ok, frame, source_timestamp_s = await asyncio.to_thread(self._read)
            if not ok or frame is None:
                is_file = Path(self.uri).exists()
                if is_file and self.loop and self._capture is not None:
                    self._capture.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    continue
                if is_file:
                    break
                self._release()
                await asyncio.sleep(reconnect_s)
                reconnect_s = min(reconnect_s * 2.0, self.reconnect_max_s)
                continue

            self._frame_index += 1
            yield FramePacket(
                camera_id=self.camera_id,
                frame_index=self._frame_index,
                captured_at=datetime.now(UTC),
                image=frame,  # type: ignore[arg-type]
                source_timestamp_s=source_timestamp_s,
            )

    def __aiter__(self) -> AsyncIterator[FramePacket]:
        return self._iter_frames()

    async def close(self) -> None:
        self._closed = True
        await asyncio.to_thread(self._release)
