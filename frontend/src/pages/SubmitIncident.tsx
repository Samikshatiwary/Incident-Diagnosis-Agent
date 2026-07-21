import { FormEvent, useState } from "react";
import { useNavigate } from "react-router-dom";
import { submitIncident } from "../api";

export default function SubmitIncident() {
  const navigate = useNavigate();
  const [rawError, setRawError] = useState("");
  const [service, setService] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const res = await submitIncident({
        raw_error: rawError,
        service: service || undefined,
      });
      navigate(`/incidents/${res.id}`);
    } catch (err) {
      setError((err as Error).message);
      setSubmitting(false);
    }
  }

  return (
    <div>
      <h1>Submit an incident</h1>
      <p className="muted">
        Paste a stack trace or error message. The agent pipeline (Week 2) will
        diagnose it; for now the incident is persisted and shown with an empty trail.
      </p>

      <form onSubmit={handleSubmit} className="form">
        <label>
          Service <span className="muted">(optional)</span>
          <input
            type="text"
            value={service}
            onChange={(e) => setService(e.target.value)}
            placeholder="orders"
          />
        </label>

        <label>
          Error / stack trace
          <textarea
            value={rawError}
            onChange={(e) => setRawError(e.target.value)}
            rows={12}
            required
            placeholder={"Traceback (most recent call last):\n  ...\nTypeError: 'NoneType' object has no attribute 'id'"}
          />
        </label>

        {error && <div className="error">{error}</div>}

        <button type="submit" className="btn btn-primary" disabled={submitting || !rawError.trim()}>
          {submitting ? "Submitting…" : "Submit incident"}
        </button>
      </form>
    </div>
  );
}
