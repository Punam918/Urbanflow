import type { ControlRecommendation, Forecast } from "../types";

type SignalPanelProps = {
  control: ControlRecommendation | null;
  forecast: Forecast | null;
};

export function SignalPanel({ control, forecast }: SignalPanelProps) {
  return (
    <section className="panel signal-panel">
      <header className="panel__header">
        <div>
          <span className="eyebrow">Decision support</span>
          <h2>Signal advisory</h2>
        </div>
        <span className="simulation-badge">SIMULATION ONLY</span>
      </header>
      {control ? (
        <div className="signal-layout">
          <div className="signal-ring">
            <strong>{control.recommended_green_s.toFixed(0)}s</strong>
            <span>green</span>
          </div>
          <div className="signal-copy">
            <span>Recommended phase</span>
            <strong>{control.recommended_phase_id.replaceAll("_", " ")}</strong>
            <p>{control.reason}</p>
          </div>
        </div>
      ) : (
        <p className="empty-copy">Awaiting enough lane observations for a recommendation.</p>
      )}
      <div className="forecast-strip">
        {(forecast?.points ?? []).map((point) => (
          <div key={point.horizon_minutes}>
            <span>+{point.horizon_minutes} min</span>
            <strong>{Math.round(point.congestion_score * 100)}%</strong>
            <small>{point.predicted_queue_length_m.toFixed(0)} m queue</small>
          </div>
        ))}
      </div>
    </section>
  );
}
