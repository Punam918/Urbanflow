import type { Alert, Camera, ControlRecommendation, Forecast, TrafficMetric } from "./types";

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

async function request<T>(path: string): Promise<T> {
  const response = await fetch(`${API_URL}${path}`);
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(`${response.status} ${response.statusText}: ${detail}`);
  }
  return (await response.json()) as T;
}

export const api = {
  baseUrl: API_URL,
  cameras: () => request<Camera[]>("/api/v1/cameras"),
  latestMetric: (cameraId: string) =>
    request<TrafficMetric>(`/api/v1/metrics/latest?camera_id=${encodeURIComponent(cameraId)}`),
  metricHistory: (cameraId: string, minutes = 60) =>
    request<TrafficMetric[]>(
      `/api/v1/metrics/history?camera_id=${encodeURIComponent(cameraId)}&minutes=${minutes}`,
    ),
  alerts: (cameraId?: string) =>
    request<Alert[]>(
      `/api/v1/alerts?limit=100${cameraId ? `&camera_id=${encodeURIComponent(cameraId)}` : ""}`,
    ),
  latestForecast: (cameraId: string) =>
    request<Forecast>(`/api/v1/forecasts/latest?camera_id=${encodeURIComponent(cameraId)}`),
  latestControl: (cameraId: string) =>
    request<ControlRecommendation>(
      `/api/v1/control/latest?camera_id=${encodeURIComponent(cameraId)}`,
    ),
  snapshotUrl: (cameraId: string) =>
    `${API_URL}/api/v1/cameras/${encodeURIComponent(cameraId)}/snapshot?t=${Date.now()}`,
};
