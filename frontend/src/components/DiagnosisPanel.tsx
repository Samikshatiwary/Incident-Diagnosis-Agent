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
          : "No diagnosis yet — the pipeline is still running."}
      </p>
    );
  }

  return (
    <div className="diagnosis">
      <ol className="hypotheses">
        {diagnosis.ranked_hypotheses.map((h, i) => {
          const pct = Math.round(h.confidence * 100);
          const level = h.confidence >= 0.7 ? "conf-high" : h.confidence >= 0.4 ? "conf-mid" : "conf-low";
          const confColor =
            h.confidence >= 0.7 ? "var(--green)" : h.confidence >= 0.4 ? "var(--amber)" : "var(--red)";
          return (
            <li key={i} className={`hypothesis${i === 0 ? " top" : ""}`}>
              <div className="hypothesis-head">
                <span className="hypothesis-rank">#{i + 1}</span>
                <span className="confidence" style={{ color: confColor }}>
                  {pct}%
                </span>
              </div>
              <div className="hypothesis-cause">{h.root_cause}</div>
              {h.responsible_commit && (
                <div className="muted" style={{ marginTop: "0.35rem", fontSize: "0.82rem" }}>
                  commit {h.responsible_commit.slice(0, 10)}
                </div>
              )}
              <div className="conf-bar">
                <div className={`conf-fill ${level}`} style={{ width: `${Math.max(3, pct)}%` }} />
              </div>
            </li>
          );
        })}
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
