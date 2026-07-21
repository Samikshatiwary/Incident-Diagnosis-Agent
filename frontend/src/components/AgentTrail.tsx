import type { AgentStep, IncidentStatus } from "../types";

// Renders each agent's intermediate input/output — the project's core
// explainability feature. Empty until the Week 2 pipeline populates AgentStep rows.
export default function AgentTrail({
  steps,
  status,
}: {
  steps: AgentStep[];
  status: IncidentStatus;
}) {
  if (steps.length === 0) {
    return (
      <p className="muted">
        {status === "received" || status === "processing"
          ? "No steps yet — the pipeline hasn't run (wired in Week 2)."
          : "No reasoning steps were recorded for this incident."}
      </p>
    );
  }

  return (
    <ol className="trail">
      {steps.map((step, i) => (
        <li key={`${step.agent_name}-${step.sequence}-${i}`} className="trail-step">
          <div className="trail-step-head">
            <span className="trail-agent">{step.agent_name}</span>
            {step.duration_ms != null && (
              <span className="muted">{step.duration_ms} ms</span>
            )}
          </div>
          <details>
            <summary>input</summary>
            <pre className="code">{JSON.stringify(step.input, null, 2)}</pre>
          </details>
          <details open>
            <summary>output</summary>
            <pre className="code">{JSON.stringify(step.output, null, 2)}</pre>
          </details>
        </li>
      ))}
    </ol>
  );
}
