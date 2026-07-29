import { FormEvent, useState } from "react";
import { submitFeedback } from "../api";
import type { Feedback, FeedbackVerdict } from "../types";

const VERDICTS: { value: FeedbackVerdict; label: string }[] = [
  { value: "correct", label: "✅ Diagnosis was correct" },
  { value: "partial", label: "🟡 Partially correct" },
  { value: "wrong", label: "❌ Diagnosis was wrong" },
];

// If feedback already exists, show it read-only. Otherwise show the form.
export default function FeedbackForm({
  incidentId,
  existing,
  onResolved,
}: {
  incidentId: number;
  existing: Feedback | null;
  onResolved: () => void;
}) {
  const [verdict, setVerdict] = useState<FeedbackVerdict>("correct");
  const [rootCause, setRootCause] = useState("");
  const [fix, setFix] = useState("");
  const [commit, setCommit] = useState("");
  const [resolvedBy, setResolvedBy] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (existing) {
    return (
      <div className="feedback-existing">
        <div className="feedback-verdict">
          {VERDICTS.find((v) => v.value === existing.verdict)?.label ?? existing.verdict}
        </div>
        {existing.actual_root_cause && (
          <p>
            <strong>Actual root cause:</strong> {existing.actual_root_cause}
          </p>
        )}
        {existing.actual_fix && (
          <p>
            <strong>Actual fix:</strong> {existing.actual_fix}
          </p>
        )}
        <div className={existing.promoted_to_kb ? "kb-badge kb-on" : "kb-badge"}>
          {existing.promoted_to_kb
            ? "✓ Added to the knowledge base — future similar incidents will learn from this."
            : "Queued for the knowledge base…"}
        </div>
      </div>
    );
  }

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      await submitFeedback(incidentId, {
        verdict,
        actual_root_cause: rootCause || undefined,
        actual_fix: fix || undefined,
        responsible_commit: commit || undefined,
        resolved_by: resolvedBy || undefined,
      });
      onResolved();
    } catch (err) {
      setError((err as Error).message);
      setSubmitting(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="form feedback-form">
      <p className="muted">
        Record what actually resolved this. A root cause + fix are fed back into the
        knowledge base so the agent learns from it.
      </p>

      <label>
        Was the diagnosis right?
        <select value={verdict} onChange={(e) => setVerdict(e.target.value as FeedbackVerdict)}>
          {VERDICTS.map((v) => (
            <option key={v.value} value={v.value}>
              {v.label}
            </option>
          ))}
        </select>
      </label>

      <label>
        Actual root cause
        <textarea
          value={rootCause}
          onChange={(e) => setRootCause(e.target.value)}
          rows={2}
          placeholder="What actually went wrong"
        />
      </label>

      <label>
        Actual fix
        <textarea
          value={fix}
          onChange={(e) => setFix(e.target.value)}
          rows={2}
          placeholder="What actually fixed it"
        />
      </label>

      <div className="feedback-row">
        <label>
          Responsible commit <span className="muted">(optional)</span>
          <input value={commit} onChange={(e) => setCommit(e.target.value)} placeholder="sha" />
        </label>
        <label>
          Your name <span className="muted">(optional)</span>
          <input value={resolvedBy} onChange={(e) => setResolvedBy(e.target.value)} />
        </label>
      </div>

      {error && <div className="error">{error}</div>}

      <button type="submit" className="btn btn-primary" disabled={submitting}>
        {submitting ? "Saving…" : "Submit resolution"}
      </button>
    </form>
  );
}
