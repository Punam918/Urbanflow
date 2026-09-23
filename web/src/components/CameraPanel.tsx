import { useEffect, useState } from "react";
import { api } from "../api";
import type { Camera, TrafficMetric } from "../types";

type CameraPanelProps = {
  camera: Camera | null;
  metric: TrafficMetric | null;
};

export function CameraPanel({ camera, metric }: CameraPanelProps) {
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    const timer = window.setInterval(() => setRevision((value) => value + 1), 2_000);
    return () => window.clearInterval(timer);
  }, []);

  if (!camera) {
    return <section className="panel empty-state">No camera selected.</section>;
  }
  return (
    <section className="panel camera-panel">
      <header className="panel__header">
        <div>
          <span className="eyebrow">Live view</span>
          <h2>{camera.name}</h2>
        </div>
        <span className={`status-pill status-pill--${camera.status}`}>{camera.status}</span>
      </header>
      <div className="camera-frame">
        <img
          key={`${camera.camera_id}-${revision}`}
          src={api.snapshotUrl(camera.camera_id)}
          alt={`Privacy-redacted live snapshot from ${camera.name}`}
          onError={(event) => {
            event.currentTarget.style.opacity = "0.25";
          }}
        />
        <div className="camera-frame__overlay">
          <span>{metric?.active_tracks ?? 0} active tracks</span>
          <span>{metric?.processing_fps.toFixed(1) ?? "0.0"} FPS</span>
        </div>
      </div>
      <footer className="privacy-note">
        <span aria-hidden="true">●</span> Redacted operational view · raw-frame storage disabled
      </footer>
    </section>
  );
}
