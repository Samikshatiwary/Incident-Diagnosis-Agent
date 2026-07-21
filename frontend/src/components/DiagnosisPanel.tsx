import type { Diagnosis, IncidentStatus } from "../types";

export default function DiagnosisPanel({
  diagnosis,
  status,
}: {
  diagnosis: Diagnosis | null;
  status: IncidentStatus;
}) {
  if (!diagnosis) {
    return (
      <p className="muted">
        {status === "failed"
          ? "Diagnosis failed for this incident."
          : "No diagnosis yet — waiting on the agent pipeline (Week 2)."}
      </p>
    );
  }

  return (
    <div className="diagnosis">
      <ol className="hypotheses">
        {diagnosis.ranked_hypotheses.map((h, i) => (
          <li key={i} className="hypothesis">
            <div className="hypothesis-head">
              <span className="hypothesis-rank">#{i + 1}</span>
              <span className="confidence">{Math.round(h.confidence * 100)}%</span>
            </div>
            <div className="hypothesis-cause">{h.root_cause}</div>
            {h.responsible_commit && (
              <div className="muted">commit {h.responsible_commit.slice(0, 10)}</div>
            )}
          </li>
        ))}
      </ol>

      {diagnosis.suggested_fix && (
        <section>
          <h3>Suggested fix</h3>
          <p>{diagnosis.suggested_fix}</p>
        </section>
      )}

      {diagnosis.report_markdown && (
        <section>
          <h3>Report</h3>
          <pre className="code">{diagnosis.report_markdown}</pre>
        </section>
      )}
    </div>
  );
}
