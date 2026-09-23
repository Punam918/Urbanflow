import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "./api";
import { AlertFeed } from "./components/AlertFeed";
import { CameraMap } from "./components/CameraMap";
import { CameraPanel } from "./components/CameraPanel";
import { KpiCard } from "./components/KpiCard";
import { SignalPanel } from "./components/SignalPanel";
import { TrafficChart } from "./components/TrafficChart";
import { useLiveFeed } from "./hooks/useLiveFeed";
import type {
  Alert,
  Camera,
  ControlRecommendation,
  EventEnvelope,
  Forecast,
  TrafficMetric,
} from "./types";

type SectionId = "overview" | "cameras" | "incidents" | "signals";

const navigation: Array<{ id: SectionId; label: string }> = [
  { id: "overview", label: "Overview" },
  { id: "cameras", label: "Cameras" },
  { id: "incidents", label: "Incidents" },
  { id: "signals", label: "Signal lab" },
];

function payloadAs<T>(event: EventEnvelope): T {
  return event.payload as unknown as T;
}

export default function App() {
  const [cameras, setCameras] = useState<Camera[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [metric, setMetric] = useState<TrafficMetric | null>(null);
  const [history, setHistory] = useState<TrafficMetric[]>([]);
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [forecast, setForecast] = useState<Forecast | null>(null);
  const [control, setControl] = useState<ControlRecommendation | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [activeSection, setActiveSection] = useState<SectionId>("overview");

  const navigateToSection = useCallback((section: SectionId) => {
    const target = document.getElementById(section);
    if (!target) return;
    setActiveSection(section);
    window.history.replaceState(null, "", `#${section}`);
    target.scrollIntoView({ behavior: "smooth", block: "start" });
  }, []);

  useEffect(() => {
    const sections = navigation
      .map(({ id }) => document.getElementById(id))
      .filter((section): section is HTMLElement => section !== null);
    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries
          .filter((entry) => entry.isIntersecting)
          .sort((left, right) => right.intersectionRatio - left.intersectionRatio)[0];
        if (visible) setActiveSection(visible.target.id as SectionId);
      },
      { rootMargin: "-15% 0px -60% 0px", threshold: [0, 0.15, 0.5] },
    );
    sections.forEach((section) => observer.observe(section));
    const hash = window.location.hash.slice(1) as SectionId;
    if (navigation.some(({ id }) => id === hash)) {
      window.requestAnimationFrame(() => navigateToSection(hash));
    }
    return () => observer.disconnect();
  }, [navigateToSection]);

  const handleEvent = useCallback(
    (event: EventEnvelope) => {
      if (event.event_type !== "camera_status" && event.camera_id !== selectedId) return;
      switch (event.event_type) {
        case "traffic_metric": {
          const next = payloadAs<TrafficMetric>(event);
          setMetric(next);
          setHistory((current) => [...current.slice(-119), next]);
          break;
        }
        case "alert":
          setAlerts((current) => [payloadAs<Alert>(event), ...current].slice(0, 100));
          break;
        case "congestion_forecast":
          setForecast(payloadAs<Forecast>(event));
          break;
        case "control_recommendation":
          setControl(payloadAs<ControlRecommendation>(event));
          break;
        case "camera_status":
          setCameras((current) =>
            current.map((camera) =>
              camera.camera_id === event.camera_id
                ? { ...camera, status: String(event.payload.status ?? camera.status) }
                : camera,
            ),
          );
          break;
      }
    },
    [selectedId],
  );
  const liveStatus = useLiveFeed(handleEvent);

  useEffect(() => {
    api
      .cameras()
      .then((items) => {
        setCameras(items);
        setSelectedId((current) => current ?? items[0]?.camera_id ?? null);
      })
      .catch((reason: unknown) => setError(reason instanceof Error ? reason.message : String(reason)));
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    setMetric(null);
    setHistory([]);
    setAlerts([]);
    setForecast(null);
    setControl(null);
    let active = true;
    setError(null);
    const load = async () => {
      const results = await Promise.allSettled([
        api.latestMetric(selectedId),
        api.metricHistory(selectedId),
        api.alerts(selectedId),
        api.latestForecast(selectedId),
        api.latestControl(selectedId),
      ]);
      if (!active) return;
      const [latest, past, incidents, prediction, advisory] = results;
      if (latest.status === "fulfilled") setMetric(latest.value);
      if (past.status === "fulfilled") setHistory(past.value);
      if (incidents.status === "fulfilled") setAlerts(incidents.value);
      if (prediction.status === "fulfilled") setForecast(prediction.value);
      if (advisory.status === "fulfilled") setControl(advisory.value);
      const failed = results.filter((result) => result.status === "rejected");
      if (failed.length) {
        setError(`${failed.length} camera data requests failed. Some panels may be unavailable while the camera starts or reconnects.`);
      }
    };
    void load();
    return () => { active = false; };
  }, [selectedId]);

  const selectedCamera = cameras.find((camera) => camera.camera_id === selectedId) ?? null;
  const criticalCount = alerts.filter((alert) => alert.severity === "critical").length;
  const occupancy = useMemo(() => {
    if (!metric?.lane_metrics.length) return 0;
    return (
      metric.lane_metrics.reduce((sum, lane) => sum + lane.occupancy_ratio, 0) /
      metric.lane_metrics.length
    );
  }, [metric]);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="/" aria-label="UrbanFlow AI home">
          <span className="brand__mark">UF</span>
          <span>
            <strong>UrbanFlow</strong>
            <small>traffic intelligence</small>
          </span>
        </a>
        <nav aria-label="Dashboard sections">
          {navigation.map(({ id, label }) => (
            <a
              key={id}
              className={`nav-link${activeSection === id ? " nav-link--active" : ""}`}
              href={`#${id}`}
              aria-current={activeSection === id ? "location" : undefined}
              onClick={(event) => {
                event.preventDefault();
                navigateToSection(id);
              }}
            >
              {label}
            </a>
          ))}
          <a className="nav-link" href={`${api.baseUrl}/docs`} target="_blank" rel="noreferrer">API docs</a>
        </nav>
        <div className="sidebar__footer">
          <span className={`connection-dot connection-dot--${liveStatus}`} />
          Live channel {liveStatus}
        </div>
      </aside>

      <main>
        <header className="topbar" id="overview">
          <div>
            <span className="eyebrow">Operations center</span>
            <h1>Intersection intelligence</h1>
          </div>
          <label className="camera-select">
            <span>Active camera</span>
            <select value={selectedId ?? ""} onChange={(event) => setSelectedId(event.target.value)}>
              {cameras.map((camera) => (
                <option key={camera.camera_id} value={camera.camera_id}>{camera.name}</option>
              ))}
            </select>
          </label>
        </header>

        {error ? <div className="error-banner" role="status">{error}</div> : null}

        <section className="kpi-grid">
          <KpiCard label="Active tracks" value={String(metric?.active_tracks ?? 0)} detail="vehicles + VRUs" />
          <KpiCard label="Average speed" value={`${metric?.average_speed_kph?.toFixed(1) ?? "—"} km/h`} detail="road-plane estimate" />
          <KpiCard label="Max queue" value={`${metric?.max_queue_length_m.toFixed(1) ?? "0.0"} m`} detail="lane-specific cluster" tone={(metric?.max_queue_length_m ?? 0) > 35 ? "warning" : "neutral"} />
          <KpiCard label="Occupancy" value={`${(occupancy * 100).toFixed(0)}%`} detail="lane ROI coverage" />
          <KpiCard label="p/frame latency" value={`${metric?.processing_latency_ms.toFixed(1) ?? "—"} ms`} detail={`${metric?.processing_fps.toFixed(1) ?? "0.0"} processing FPS`} tone={(metric?.processing_latency_ms ?? 0) > 100 ? "warning" : "good"} />
          <KpiCard label="Critical incidents" value={String(criticalCount)} detail="open in current feed" tone={criticalCount ? "critical" : "good"} />
        </section>

        <section className="primary-grid" id="cameras">
          <CameraPanel camera={selectedCamera} metric={metric} />
          <div className="panel map-panel">
            <header className="panel__header">
              <div><span className="eyebrow">Fleet</span><h2>Camera map</h2></div>
              <span className="count-badge">{cameras.length}</span>
            </header>
            <CameraMap cameras={cameras} selectedId={selectedId} onSelect={setSelectedId} />
          </div>
        </section>

        <section className="secondary-grid">
          <TrafficChart history={history} />
          <div id="incidents"><AlertFeed alerts={alerts} /></div>
        </section>

        <div id="signals"><SignalPanel control={control} forecast={forecast} /></div>
        <footer className="page-footer">UrbanFlow AI · advisory analytics only · no direct signal actuation</footer>
      </main>
    </div>
  );
}
