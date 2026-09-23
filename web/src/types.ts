export type Camera = {
  camera_id: string;
  name: string;
  source_uri: string;
  latitude: number | null;
  longitude: number | null;
  status: string;
  last_seen_at: string | null;
  config: {
    privacy?: { redact_people?: boolean; redact_plates?: boolean };
    lanes?: Array<{ id: string; name: string }>;
  };
};

export type LaneMetric = {
  lane_id: string;
  active_tracks: number;
  interval_count: number;
  class_counts: Record<string, number>;
  average_speed_kph: number | null;
  occupancy_ratio: number;
  stopped_count: number;
  queue_length_m: number;
  queue_vehicle_count: number;
};

export type TrafficMetric = {
  metric_id: string;
  camera_id: string;
  observed_at: string;
  interval_s: number;
  lane_metrics: LaneMetric[];
  active_tracks: number;
  total_interval_count: number;
  average_speed_kph: number | null;
  max_queue_length_m: number;
  processing_latency_ms: number;
  source_fps: number;
  processing_fps: number;
};

export type Alert = {
  alert_id: string;
  camera_id: string;
  observed_at: string;
  alert_type: string;
  severity: "info" | "warning" | "critical";
  status: string;
  title: string;
  description: string;
  lane_id: string | null;
  confidence: number;
};

export type ForecastPoint = {
  horizon_minutes: number;
  predicted_volume: number;
  predicted_queue_length_m: number;
  congestion_score: number;
};

export type Forecast = {
  forecast_id: string;
  camera_id: string;
  observed_at: string;
  model_version: string;
  points: ForecastPoint[];
};

export type ControlRecommendation = {
  recommendation_id: string;
  camera_id: string;
  intersection_id: string;
  observed_at: string;
  controller: string;
  current_phase_id: string | null;
  recommended_phase_id: string;
  recommended_green_s: number;
  phase_pressures: Record<string, number>;
  reason: string;
  simulation_only: boolean;
};

export type EventEnvelope = {
  schema_version: string;
  event_id: string;
  event_type: string;
  camera_id: string;
  occurred_at: string;
  payload: Record<string, unknown>;
};
