import type { Alert } from "../types";

type AlertFeedProps = { alerts: Alert[] };

export function AlertFeed({ alerts }: AlertFeedProps) {
  return (
    <section className="panel alert-feed">
      <header className="panel__header">
        <div>
          <span className="eyebrow">Operations</span>
          <h2>Incident feed</h2>
        </div>
        <span className="count-badge">{alerts.length}</span>
      </header>
      <div className="alert-feed__list">
        {alerts.length === 0 ? (
          <p className="empty-copy">No open alerts for the selected camera.</p>
        ) : (
          alerts.slice(0, 8).map((alert) => (
            <article className={`alert-item alert-item--${alert.severity}`} key={alert.alert_id}>
              <div className="alert-item__marker" />
              <div>
                <div className="alert-item__topline">
                  <strong>{alert.title}</strong>
                  <time>{new Date(alert.observed_at).toLocaleTimeString()}</time>
                </div>
                <p>{alert.description}</p>
                <span>{alert.lane_id ?? "intersection"} · {(alert.confidence * 100).toFixed(0)}%</span>
              </div>
            </article>
          ))
        )}
      </div>
    </section>
  );
}
