from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator

from urbanflow.domain.frame import FramePacket


class VideoSource(ABC):
    @abstractmethod
    def __aiter__(self) -> AsyncIterator[FramePacket]:
        """Yield timestamped frames."""

    @abstractmethod
    async def close(self) -> None:
        """Release source resources."""
