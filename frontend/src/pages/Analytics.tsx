import { useEffect, useState } from "react";
import { getAnalytics } from "../api";
import type { Analytics as AnalyticsData } from "../types";

function StatTile({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="stat-tile">
      <div className="stat-value">{value}</div>
      <div className="stat-label">{label}</div>
      {sub && <div className="stat-sub muted">{sub}</div>}
    </div>
  );
}

// A labelled horizontal bar, width proportional to `value / max`.
function Bar({ label, value, max, suffix }: { label: string; value: number; max: number; suffix?: string }) {
  const pct = max > 0 ? Math.max(2, Math.round((value / max) * 100)) : 0;
  return (
    <div className="bar-row">
      <span className="bar-label">{label}</span>
      <span className="bar-track">
        <span className="bar-fill" style={{ width: `${pct}%` }} />
      </span>
      <span className="bar-value muted">
        {value}
        {suffix ?? ""}
      </span>
    </div>
  );
}

export default function Analytics() {
  const [data, setData] = useState<AnalyticsData | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getAnalytics()
      .then(setData)
      .catch((e: Error) => setError(e.message));
  }, []);

  if (error) return <div className="error">Failed to load analytics: {error}</div>;
  if (!data)
    return (
      <div>
        <div className="skeleton skel-line" style={{ width: "25%", height: 26 }} />
        <div className="stat-grid">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="skeleton skel-block" style={{ height: 92 }} />
          ))}
        </div>
        <div className="skeleton skel-block" style={{ height: 200 }} />
      </div>
    );

  const confidencePct =
    data.mean_confidence != null ? `${Math.round(data.mean_confidence * 100)}%` : "—";
  const maxService = Math.max(1, ...data.by_service.map((s) => s.count));
  const maxTiming = Math.max(1, ...data.agent_timings.map((a) => a.avg_ms));

  return (
    <div>
      <div className="page-head">
        <h1>Analytics</h1>
      </div>

      <div className="stat-grid">
        <StatTile label="Total incidents" value={String(data.totals.incidents)} />
        <StatTile
          label="Resolved"
          value={String(data.totals.resolved)}
          sub={`${Math.round(data.totals.resolution_rate * 100)}% resolution rate`}
        />
        <StatTile label="Mean confidence" value={confidencePct} sub="top hypothesis" />
        <StatTile
          label="Avg pipeline time"
          value={`${(data.avg_pipeline_ms / 1000).toFixed(1)}s`}
          sub="all 6 agents"
        />
      </div>

      <section>
        <h2>🔁 Recurring errors</h2>
        {data.recurring.length === 0 ? (
          <p className="muted">No error signature has recurred yet.</p>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Error signature</th>
                  <th>Occurrences</th>
                  <th>Last seen</th>
                </tr>
              </thead>
              <tbody>
                {data.recurring.map((r) => (
                  <tr key={r.signature}>
                    <td className="sig-cell">{r.signature}</td>
                    <td>
                      <span className="recur-count">×{r.count}</span>
                    </td>
                    <td className="muted">
                      {r.last_seen ? new Date(r.last_seen).toLocaleDateString() : "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <div className="analytics-cols">
        <section>
          <h2>Incidents by service</h2>
          {data.by_service.map((s) => (
            <Bar key={s.service} label={s.service} value={s.count} max={maxService} />
          ))}
        </section>

        <section>
          <h2>Avg time per agent</h2>
          {data.agent_timings.map((a) => (
            <Bar key={a.agent} label={a.agent} value={a.avg_ms} max={maxTiming} suffix=" ms" />
          ))}
        </section>
      </div>
    </div>
  );
}
