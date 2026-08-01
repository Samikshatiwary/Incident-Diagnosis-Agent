import type { Analytics } from "../types";

// A dense horizontal strip of key metrics, shown at the top of data pages.
export default function MetricsStrip({ stats }: { stats: Analytics | null }) {
  if (!stats) return <div className="metrics-strip skeleton" style={{ height: 58 }} />;

  const conf =
    stats.mean_confidence != null ? `${Math.round(stats.mean_confidence * 100)}%` : "—";
  const items: [string, string | number][] = [
    ["incidents", stats.totals.incidents],
    ["diagnosed", stats.by_status["diagnosed"] ?? 0],
    ["resolved", stats.totals.resolved],
    ["mean conf", conf],
    ["avg pipeline", `${(stats.avg_pipeline_ms / 1000).toFixed(1)}s`],
  ];

  return (
    <div className="metrics-strip">
      {items.map(([k, v]) => (
        <div className="metric" key={k}>
          <div className="v">{v}</div>
          <div className="k">{k}</div>
        </div>
      ))}
    </div>
  );
}
