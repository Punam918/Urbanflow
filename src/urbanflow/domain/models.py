from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from math import hypot
from typing import Annotated, Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

Point = tuple[float, float]
Polygon = list[Point]


class ObjectClass(StrEnum):
    PERSON = "person"
    BICYCLE = "bicycle"
    CAR = "car"
    MOTORCYCLE = "motorcycle"
    BUS = "bus"
    TRUCK = "truck"
    LICENSE_PLATE = "license_plate"
    OTHER = "other"


VEHICLE_CLASSES = {
    ObjectClass.BICYCLE.value,
    ObjectClass.CAR.value,
    ObjectClass.MOTORCYCLE.value,
    ObjectClass.BUS.value,
    ObjectClass.TRUCK.value,
}


class BBox(BaseModel):
    model_config = ConfigDict(frozen=True)

    x1: float
    y1: float
    x2: float
    y2: float

    @model_validator(mode="after")
    def validate_extent(self) -> BBox:
        if self.x2 <= self.x1 or self.y2 <= self.y1:
            raise ValueError("bbox must have positive width and height")
        return self

    @property
    def width(self) -> float:
        return self.x2 - self.x1

    @property
    def height(self) -> float:
        return self.y2 - self.y1

    @property
    def area(self) -> float:
        return self.width * self.height

    @property
    def center(self) -> Point:
        return ((self.x1 + self.x2) / 2.0, (self.y1 + self.y2) / 2.0)

    @property
    def bottom_center(self) -> Point:
        return ((self.x1 + self.x2) / 2.0, self.y2)

    def clip(self, width: int, height: int) -> BBox:
        x1 = min(max(self.x1, 0.0), max(width - 1.0, 0.0))
        y1 = min(max(self.y1, 0.0), max(height - 1.0, 0.0))
        x2 = min(max(self.x2, x1 + 1.0), float(width))
        y2 = min(max(self.y2, y1 + 1.0), float(height))
        return BBox(x1=x1, y1=y1, x2=x2, y2=y2)

    def iou(self, other: BBox) -> float:
        ix1 = max(self.x1, other.x1)
        iy1 = max(self.y1, other.y1)
        ix2 = min(self.x2, other.x2)
        iy2 = min(self.y2, other.y2)
        iw = max(0.0, ix2 - ix1)
        ih = max(0.0, iy2 - iy1)
        intersection = iw * ih
        union = self.area + other.area - intersection
        return intersection / union if union > 0 else 0.0


class Detection(BaseModel):
    bbox: BBox
    label: str
    class_id: int
    confidence: Annotated[float, Field(ge=0.0, le=1.0)]
    embedding: list[float] | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)


class TrackedObject(BaseModel):
    track_id: int
    global_id: str | None = None
    bbox: BBox
    label: str
    class_id: int
    confidence: Annotated[float, Field(ge=0.0, le=1.0)]
    image_position: Point
    world_position: Point | None = None
    velocity_mps: Point | None = None
    speed_kph: float | None = None
    lane_id: str | None = None
    is_stopped: bool = False
    age_s: float = 0.0
    dwell_s: float = 0.0
    embedding: list[float] | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)


class DetectorConfig(BaseModel):
    backend: str = "synthetic"
    model: str = "yolo11n.pt"
    confidence: float = 0.25
    iou: float = 0.55
    image_size: int = 640
    device: str = "cpu"
    classes: list[int] = [0, 1, 2, 3, 5, 7]
    class_names: dict[int, str] = {
        0: "person",
        1: "bicycle",
        2: "car",
        3: "motorcycle",
        5: "bus",
        7: "truck",
    }
    synthetic_miss_rate: float = 0.02
    synthetic_position_noise_px: float = 1.5


class TrackerConfig(BaseModel):
    backend: str = "iou"
    iou_threshold: float = 0.25
    max_age_frames: int = 20
    min_hits: int = 2
    reid_weights: str | None = None
    device: str = "cpu"
    half: bool = False
    parameters: dict[str, Any] = Field(default_factory=dict)


class CalibrationConfig(BaseModel):
    homography: list[list[float]]
    unit: str = "meter"
    source: str = "manual"
    reprojection_error_px: float | None = None

    @model_validator(mode="after")
    def validate_matrix(self) -> CalibrationConfig:
        if len(self.homography) != 3 or any(len(row) != 3 for row in self.homography):
            raise ValueError("homography must be a 3x3 matrix")
        return self


class LaneConfig(BaseModel):
    id: str
    name: str
    polygon: Polygon
    queue_zone: Polygon
    stop_line: tuple[Point, Point]
    direction_image: Point
    saturation_flow_veh_per_s: float = 0.5
    max_queue_gap_m: float = 12.0
    default_vehicle_length_m: float = 5.0


class ZoneConfig(BaseModel):
    id: str
    polygon: Polygon


class SignalPhaseConfig(BaseModel):
    id: str
    served_lanes: list[str]
    minimum_green_s: float = 8.0
    maximum_green_s: float = 40.0
    yellow_s: float = 3.0
    all_red_s: float = 1.0


class SignalConfig(BaseModel):
    intersection_id: str
    phases: list[SignalPhaseConfig]
    decision_interval_s: float = 5.0
    hysteresis_ratio: float = 1.15


class PrivacyConfig(BaseModel):
    redact_people: bool = True
    redact_plates: bool = True
    store_raw_frames: bool = False
    raw_retention_hours: int = 0
    derived_retention_days: int = 30
    enforcement_mode: bool = False


class CameraConfig(BaseModel):
    id: str
    name: str
    source_uri: str
    latitude: float | None = None
    longitude: float | None = None
    fps_hint: float = 15.0
    loop: bool = True
    detector: DetectorConfig = Field(default_factory=DetectorConfig)
    tracker: TrackerConfig = Field(default_factory=TrackerConfig)
    calibration: CalibrationConfig | None = None
    lanes: list[LaneConfig]
    conflict_zones: list[ZoneConfig] = Field(default_factory=list)
    signal: SignalConfig | None = None
    privacy: PrivacyConfig = Field(default_factory=PrivacyConfig)


class LaneMetric(BaseModel):
    lane_id: str
    active_tracks: int
    interval_count: int
    class_counts: dict[str, int]
    average_speed_kph: float | None
    occupancy_ratio: float
    stopped_count: int
    queue_length_m: float
    queue_vehicle_count: int


class TrafficMetric(BaseModel):
    metric_id: str = Field(default_factory=lambda: str(uuid4()))
    camera_id: str
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    interval_s: float
    lane_metrics: list[LaneMetric]
    active_tracks: int
    total_interval_count: int
    average_speed_kph: float | None
    max_queue_length_m: float
    processing_latency_ms: float
    source_fps: float
    processing_fps: float
    metadata: dict[str, Any] = Field(default_factory=dict)


class AlertType(StrEnum):
    STOPPED_VEHICLE = "stopped_vehicle"
    WRONG_WAY = "wrong_way"
    PEDESTRIAN_CONFLICT = "pedestrian_conflict"
    CAMERA_QUALITY = "camera_quality"
    MODEL_DRIFT = "model_drift"
    PIPELINE_FAILURE = "pipeline_failure"


class AlertSeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class AlertStatus(StrEnum):
    OPEN = "open"
    ACKNOWLEDGED = "acknowledged"
    CLOSED = "closed"


class Alert(BaseModel):
    alert_id: str = Field(default_factory=lambda: str(uuid4()))
    camera_id: str
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    alert_type: AlertType
    severity: AlertSeverity
    status: AlertStatus = AlertStatus.OPEN
    title: str
    description: str
    lane_id: str | None = None
    track_ids: list[int] = Field(default_factory=list)
    confidence: Annotated[float, Field(ge=0.0, le=1.0)] = 1.0
    evidence_path: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class ControlRecommendation(BaseModel):
    recommendation_id: str = Field(default_factory=lambda: str(uuid4()))
    camera_id: str
    intersection_id: str
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    controller: str
    current_phase_id: str | None
    recommended_phase_id: str
    recommended_green_s: float
    phase_pressures: dict[str, float]
    reason: str
    simulation_only: bool = True
    safeguards: dict[str, Any] = Field(default_factory=dict)


class DriftReport(BaseModel):
    report_id: str = Field(default_factory=lambda: str(uuid4()))
    camera_id: str
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    brightness_mean: float
    blur_variance: float
    dark_pixel_ratio: float
    bright_pixel_ratio: float
    mean_confidence: float | None
    class_distribution: dict[str, float]
    confidence_psi: float | None = None
    class_js_divergence: float | None = None
    degraded: bool
    reasons: list[str] = Field(default_factory=list)


class ReviewStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPORTED = "exported"


class ReviewItem(BaseModel):
    review_id: str = Field(default_factory=lambda: str(uuid4()))
    camera_id: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    status: ReviewStatus = ReviewStatus.PENDING
    reason: str
    image_path: str
    annotation: dict[str, Any]
    confidence: float


class AuditRecord(BaseModel):
    audit_id: str = Field(default_factory=lambda: str(uuid4()))
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    actor: str
    action: str
    resource_type: str
    resource_id: str
    details: dict[str, Any] = Field(default_factory=dict)


def euclidean(a: Point, b: Point) -> float:
    return hypot(a[0] - b[0], a[1] - b[1])

class ForecastPoint(BaseModel):
    horizon_minutes: int
    predicted_volume: float
    predicted_queue_length_m: float
    congestion_score: float


class CongestionForecast(BaseModel):
    forecast_id: str = Field(default_factory=lambda: str(uuid4()))
    camera_id: str
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    model_version: str
    points: list[ForecastPoint]
    details: dict[str, Any] = Field(default_factory=dict)

class CameraFleetConfig(BaseModel):
    cameras: list[CameraConfig]
