from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import uuid4

import numpy as np


@dataclass(slots=True)
class _IdentityRecord:
    global_id: str
    camera_id: str
    local_track_id: int
    embedding: np.ndarray
    last_seen: datetime


class CrossCameraMatcher:
    """Time-bounded cosine matcher for externally produced ReID embeddings."""

    def __init__(self, similarity_threshold: float = 0.82, retention_s: float = 120.0) -> None:
        self.similarity_threshold = similarity_threshold
        self.retention = timedelta(seconds=retention_s)
        self._records: list[_IdentityRecord] = []
        self._local_to_global: dict[tuple[str, int], str] = {}

    def assign(
        self,
        camera_id: str,
        local_track_id: int,
        embedding: list[float] | np.ndarray,
        observed_at: datetime,
    ) -> str:
        local_key = (camera_id, local_track_id)
        existing = self._local_to_global.get(local_key)
        vector = np.asarray(embedding, dtype=np.float32)
        norm = float(np.linalg.norm(vector))
        if norm <= 1e-12:
            return existing or f"local:{camera_id}:{local_track_id}"
        vector /= norm
        self._prune(observed_at)
        if existing is not None:
            self._upsert(existing, camera_id, local_track_id, vector, observed_at)
            return existing

        best: _IdentityRecord | None = None
        best_similarity = -1.0
        for record in self._records:
            if record.camera_id == camera_id:
                continue
            similarity = float(np.dot(vector, record.embedding))
            if similarity > best_similarity:
                best_similarity = similarity
                best = record
        global_id = (
            best.global_id
            if best is not None and best_similarity >= self.similarity_threshold
            else str(uuid4())
        )
        self._local_to_global[local_key] = global_id
        self._upsert(global_id, camera_id, local_track_id, vector, observed_at)
        return global_id

    def _upsert(
        self,
        global_id: str,
        camera_id: str,
        local_track_id: int,
        embedding: np.ndarray,
        observed_at: datetime,
    ) -> None:
        self._records = [
            record
            for record in self._records
            if not (record.camera_id == camera_id and record.local_track_id == local_track_id)
        ]
        self._records.append(
            _IdentityRecord(
                global_id=global_id,
                camera_id=camera_id,
                local_track_id=local_track_id,
                embedding=embedding,
                last_seen=observed_at,
            )
        )

    def _prune(self, now: datetime) -> None:
        cutoff = now - self.retention
        self._records = [record for record in self._records if record.last_seen >= cutoff]
