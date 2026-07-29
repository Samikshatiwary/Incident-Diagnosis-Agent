// Live per-agent progress, driven by the SSE stream. Shown while an incident is
// still processing; once finished, the detail page swaps in the full AgentTrail.

export type AgentLiveStatus = "running" | "done";
export type LiveState = Record<string, { status: AgentLiveStatus; duration_ms?: number }>;

const AGENTS: [string, string][] = [
  ["ingest", "Ingest"],
  ["deploy_correlator", "Deploy Correlator"],
  ["code_context", "Code Context"],
  ["historical_incident", "Historical Incident"],
  ["diagnosis", "Diagnosis"],
  ["reporter", "Reporter"],
];

export default function LiveProgress({ live }: { live: LiveState }) {
  return (
    <ol className="live">
      {AGENTS.map(([key, label]) => {
        const state = live[key];
        const cls =
          state?.status === "done"
            ? "live-done"
            : state?.status === "running"
              ? "live-running"
              : "live-pending";
        const icon = state?.status === "done" ? "✓" : state?.status === "running" ? "●" : "○";
        return (
          <li key={key} className={`live-row ${cls}`}>
            <span className="live-icon">{icon}</span>
            <span className="live-label">{label}</span>
            {state?.status === "running" && <span className="muted">working…</span>}
            {state?.duration_ms != null && <span className="muted">{state.duration_ms} ms</span>}
          </li>
        );
      })}
    </ol>
  );
}
