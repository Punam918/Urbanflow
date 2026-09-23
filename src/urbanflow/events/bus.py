from __future__ import annotations

import asyncio
import contextlib
import logging
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from typing import TYPE_CHECKING

from urbanflow.events.schemas import EventEnvelope, EventType, TOPICS

if TYPE_CHECKING:
    from urbanflow.settings import Settings

logger = logging.getLogger(__name__)


class EventBus(ABC):
    @abstractmethod
    async def start(self) -> None:
        """Initialize transport resources."""

    @abstractmethod
    async def close(self) -> None:
        """Release transport resources."""

    @abstractmethod
    async def publish(self, event: EventEnvelope) -> None:
        """Publish one event."""

    @abstractmethod
    def subscribe(self, event_types: set[EventType] | None = None) -> AsyncIterator[EventEnvelope]:
        """Subscribe to events until cancelled."""


class MemoryEventBus(EventBus):
    def __init__(self, max_queue_size: int = 2_000) -> None:
        self._subscribers: set[asyncio.Queue[EventEnvelope]] = set()
        self._max_queue_size = max_queue_size
        self._closed = False

    async def start(self) -> None:
        self._closed = False

    async def close(self) -> None:
        self._closed = True
        self._subscribers.clear()

    async def publish(self, event: EventEnvelope) -> None:
        for queue in list(self._subscribers):
            if queue.full():
                with contextlib.suppress(asyncio.QueueEmpty):
                    queue.get_nowait()
            await queue.put(event)

    async def _iter_events(
        self,
        event_types: set[EventType] | None,
    ) -> AsyncIterator[EventEnvelope]:
        queue: asyncio.Queue[EventEnvelope] = asyncio.Queue(maxsize=self._max_queue_size)
        self._subscribers.add(queue)
        try:
            while not self._closed:
                event = await queue.get()
                if event_types is None or event.event_type in event_types:
                    yield event
        finally:
            self._subscribers.discard(queue)

    def subscribe(self, event_types: set[EventType] | None = None) -> AsyncIterator[EventEnvelope]:
        return self._iter_events(event_types)


class KafkaEventBus(EventBus):
    def __init__(
        self,
        bootstrap_servers: str,
        group_id: str,
        auto_offset_reset: str = "latest",
    ) -> None:
        self.bootstrap_servers = bootstrap_servers
        self.group_id = group_id
        self.auto_offset_reset = auto_offset_reset
        self._producer: object | None = None

    async def start(self) -> None:
        from aiokafka import AIOKafkaProducer

        last_error: Exception | None = None
        for attempt in range(8):
            producer = AIOKafkaProducer(
                bootstrap_servers=self.bootstrap_servers,
                acks="all",
                enable_idempotence=True,
                compression_type="gzip",
            )
            try:
                await producer.start()
            except Exception as exc:
                last_error = exc
                with contextlib.suppress(Exception):
                    await producer.stop()
                if attempt == 7:
                    break
                await asyncio.sleep(min(15.0, 2.0**attempt))
                continue
            self._producer = producer
            logger.info("Kafka producer connected to %s", self.bootstrap_servers)
            return
        raise RuntimeError(
            f"Could not connect Kafka producer to {self.bootstrap_servers}"
        ) from last_error

    async def close(self) -> None:
        if self._producer is not None:
            await self._producer.stop()  # type: ignore[attr-defined]
            self._producer = None

    async def publish(self, event: EventEnvelope) -> None:
        if self._producer is None:
            raise RuntimeError("KafkaEventBus.start() must be called before publish()")
        topic = TOPICS[event.event_type]
        await self._producer.send_and_wait(  # type: ignore[attr-defined]
            topic,
            event.to_bytes(),
            key=event.camera_id.encode("utf-8"),
        )

    async def _iter_events(
        self,
        event_types: set[EventType] | None,
    ) -> AsyncIterator[EventEnvelope]:
        from aiokafka import AIOKafkaConsumer

        selected = event_types or set(EventType)
        topics = [TOPICS[event_type] for event_type in selected]
        consumer = AIOKafkaConsumer(
            *topics,
            bootstrap_servers=self.bootstrap_servers,
            group_id=self.group_id,
            enable_auto_commit=True,
            auto_offset_reset=self.auto_offset_reset,
        )
        await consumer.start()
        try:
            async for message in consumer:
                try:
                    yield EventEnvelope.from_bytes(message.value)
                except Exception:
                    logger.exception("Dropping invalid event from topic %s", message.topic)
        finally:
            await consumer.stop()

    def subscribe(self, event_types: set[EventType] | None = None) -> AsyncIterator[EventEnvelope]:
        return self._iter_events(event_types)


def create_event_bus(settings: Settings, group_suffix: str = "") -> EventBus:
    if settings.event_bus == "kafka":
        group_id = settings.kafka_group_id
        if group_suffix:
            group_id = f"{group_id}-{group_suffix}"
        return KafkaEventBus(
            bootstrap_servers=settings.kafka_bootstrap_servers,
            group_id=group_id,
            auto_offset_reset=settings.kafka_auto_offset_reset,
        )
    return MemoryEventBus()
