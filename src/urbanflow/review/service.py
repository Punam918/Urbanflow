from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import cv2

from urbanflow.domain.frame import FramePacket
from urbanflow.domain.models import Alert, Detection, ReviewItem


class ReviewService:
    def __init__(
        self,
        artifact_dir: str | Path,
        confidence_threshold: float = 0.45,
        cooldown_s: float = 5.0,
    ) -> None:
        self.root = Path(artifact_dir) / "review"
        self.root.mkdir(parents=True, exist_ok=True)
        self.confidence_threshold = confidence_threshold
        self.cooldown = timedelta(seconds=cooldown_s)
        self._last_created: dict[str, datetime] = {}

    def create_from_low_confidence(
        self,
        frame: FramePacket,
        detections: list[Detection],
    ) -> list[ReviewItem]:
        candidates = [
            detection for detection in detections if detection.confidence < self.confidence_threshold
        ]
        if not candidates:
            return []
        key = f"{frame.camera_id}:low_confidence"
        if not self._eligible(key, frame.captured_at):
            return []
        items: list[ReviewItem] = []
        for index, detection in enumerate(candidates[:3]):
            filename = f"{frame.camera_id}_{frame.frame_index}_{index}.jpg"
            path = self.root / filename
            cv2.imwrite(str(path), frame.image)
            items.append(
                ReviewItem(
                    camera_id=frame.camera_id,
                    created_at=frame.captured_at,
                    reason="low_confidence_detection",
                    image_path=str(path),
                    annotation=detection.model_dump(mode="json"),
                    confidence=detection.confidence,
                )
            )
        return items

    def create_from_alert(self, frame: FramePacket, alert: Alert) -> ReviewItem | None:
        if alert.confidence >= 0.75:
            return None
        key = f"{frame.camera_id}:{alert.alert_type.value}:{'-'.join(map(str, alert.track_ids))}"
        if not self._eligible(key, frame.captured_at):
            return None
        path = self.root / f"alert_{alert.alert_id}.jpg"
        cv2.imwrite(str(path), frame.image)
        return ReviewItem(
            camera_id=frame.camera_id,
            created_at=frame.captured_at,
            reason=f"low_confidence_{alert.alert_type.value}",
            image_path=str(path),
            annotation=alert.model_dump(mode="json"),
            confidence=alert.confidence,
        )

    def _eligible(self, key: str, now: datetime) -> bool:
        previous = self._last_created.get(key)
        if previous is not None and now - previous < self.cooldown:
            return False
        self._last_created[key] = now
        return True
