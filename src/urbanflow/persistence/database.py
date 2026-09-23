from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from urbanflow.persistence.models import Base

logger = logging.getLogger(__name__)


class Database:
    def __init__(self, url: str, echo: bool = False) -> None:
        self.url = url
        self.engine = create_async_engine(url, echo=echo, pool_pre_ping=True)
        self.session_factory = async_sessionmaker(self.engine, expire_on_commit=False)

    async def initialize(self) -> None:
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        if self.url.startswith("postgresql"):
            await self._initialize_timescale()

    async def _initialize_timescale(self) -> None:
        try:
            async with self.engine.begin() as connection:
                await connection.execute(text("CREATE EXTENSION IF NOT EXISTS timescaledb"))
                await connection.execute(
                    text(
                        "SELECT create_hypertable('traffic_metrics', 'observed_at', "
                        "if_not_exists => TRUE, migrate_data => TRUE)"
                    )
                )
        except SQLAlchemyError:
            logger.warning(
                "TimescaleDB extension/hypertable initialization failed; continuing with PostgreSQL tables",
                exc_info=True,
            )

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        async with self.session_factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    async def close(self) -> None:
        await self.engine.dispose()
