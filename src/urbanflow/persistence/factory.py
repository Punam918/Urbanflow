from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import text

from urbanflow.persistence.contracts import Repository
from urbanflow.persistence.database import Database
from urbanflow.persistence.memory import MemoryRepository
from urbanflow.persistence.repository import UrbanFlowRepository


@dataclass(slots=True)
class StorageRuntime:
    repository: Repository
    database: Database | None
    backend: str

    async def ping(self) -> None:
        if self.database is None:
            return
        async with self.database.engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    async def close(self) -> None:
        if self.database is not None:
            await self.database.close()


async def create_storage(database_url: str) -> StorageRuntime:
    if database_url in {"memory://", "memory"}:
        return StorageRuntime(
            repository=MemoryRepository(),
            database=None,
            backend="memory",
        )
    database = Database(database_url)
    await database.initialize()
    return StorageRuntime(
        repository=UrbanFlowRepository(database),
        database=database,
        backend="timescaledb" if database_url.startswith("postgresql") else "sqlite",
    )
