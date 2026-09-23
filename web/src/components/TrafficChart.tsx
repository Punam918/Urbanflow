import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { TrafficMetric } from "../types";

type TrafficChartProps = { history: TrafficMetric[] };

export function TrafficChart({ history }: TrafficChartProps) {
  const data = history.map((point) => ({
    time: new Date(point.observed_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    volume: point.total_interval_count,
    queue: point.max_queue_length_m,
  }));
  return (
    <section className="panel chart-panel">
      <header className="panel__header">
        <div>
          <span className="eyebrow">Last 60 minutes</span>
          <h2>Volume and maximum queue</h2>
        </div>
      </header>
      <div className="chart-wrap">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={data} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
            <defs>
              <linearGradient id="volumeFill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="currentColor" stopOpacity={0.35} />
                <stop offset="100%" stopColor="currentColor" stopOpacity={0.02} />
              </linearGradient>
            </defs>
            <CartesianGrid strokeDasharray="3 6" vertical={false} />
            <XAxis dataKey="time" tickLine={false} axisLine={false} minTickGap={40} />
            <YAxis tickLine={false} axisLine={false} />
            <Tooltip contentStyle={{ background: "#101a2c", border: "1px solid #26344b" }} />
            <Area type="monotone" dataKey="volume" stroke="currentColor" fill="url(#volumeFill)" />
            <Area type="monotone" dataKey="queue" stroke="currentColor" fillOpacity={0} />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </section>
  );
}
