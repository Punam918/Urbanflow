from __future__ import annotations

from urllib.parse import parse_qs, urlparse

from urbanflow.domain.models import CameraConfig
from urbanflow.ingestion.base import VideoSource
from urbanflow.ingestion.opencv_source import OpenCVSource
from urbanflow.ingestion.synthetic import SyntheticIntersectionSource


def create_source(
    camera: CameraConfig,
    *,
    realtime: bool = True,
    duration_s: float | None = None,
) -> VideoSource:
    if camera.source_uri.startswith("synthetic://"):
        parsed = urlparse(camera.source_uri)
        query = parse_qs(parsed.query)
        seed = int(query.get("seed", ["7"])[0])
        width = int(query.get("width", ["1280"])[0])
        height = int(query.get("height", ["720"])[0])
        return SyntheticIntersectionSource(
            camera_id=camera.id,
            fps=camera.fps_hint,
            width=width,
            height=height,
            seed=seed,
            realtime=realtime,
            duration_s=duration_s,
        )
    return OpenCVSource(
        camera_id=camera.id,
        uri=camera.source_uri,
        fps_hint=camera.fps_hint,
        loop=camera.loop,
    )
