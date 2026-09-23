from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import numpy as np


@dataclass(slots=True)
class FramePacket:
    camera_id: str
    frame_index: int
    captured_at: datetime
    image: np.ndarray
    source_timestamp_s: float | None = None
    metadata: dict[str, Any] = field(default_factory=dict)
