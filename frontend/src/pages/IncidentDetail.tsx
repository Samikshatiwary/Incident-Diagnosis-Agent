import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getIncident } from "../api";
import type { Incident } from "../types";
import StatusBadge from "../components/StatusBadge";
import AgentTrail from "../components/AgentTrail";
import DiagnosisPanel from "../components/DiagnosisPanel";
import FeedbackForm from "../components/FeedbackForm";

// While an incident is still processing, poll so the reasoning trail and
// diagnosis appear as the pipeline completes (relevant once Week 2 lands).
const POLL_MS = 3000;
const ACTIVE = new Set(["received", "processing"]);

export default function IncidentDetail() {
  const { id } = useParams();
  const incidentId = Number(id);
  const [incident, setIncident] = useState<Incident | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const timer = useRef<number | undefined>(undefined);

  useEffect(() => {
    let cancelled = false;

    async function tick() {
      try {
        const data = await getIncident(incidentId);
        if (cancelled) return;
        setIncident(data);
        if (ACTIVE.has(data.status)) {
          timer.current = window.setTimeout(tick, POLL_MS);
        }
      } catch (e) {
        if (!cancelled) setError((e as Error).message);
      }
    }

    tick();
    return () => {
      cancelled = true;
      if (timer.current) window.clearTimeout(timer.current);
    };
  }, [incidentId, reloadKey]);

  if (error) return <div className="error">Failed to load incident: {error}</div>;
  if (!incident) return <div className="muted">Loading…</div>;

  return (
    <div className="detail">
      <Link to="/" className="muted">
        ← All incidents
      </Link>

      <div className="detail-head">
        <h1>Incident #{incident.id}</h1>
        <StatusBadge status={incident.status} />
      </div>
      <div className="muted">
        {incident.service || "unknown service"} ·{" "}
        {new Date(incident.created_at).toLocaleString()}
      </div>

      <section>
        <h2>Raw error</h2>
        <pre className="code">{incident.raw_error}</pre>
      </section>

      <section>
        <h2>Reasoning trail</h2>
        <AgentTrail steps={incident.steps} status={incident.status} />
      </section>

      <section>
        <h2>Diagnosis</h2>
        <DiagnosisPanel diagnosis={incident.diagnosis} status={incident.status} />
      </section>

      {(incident.status === "diagnosed" ||
        incident.status === "resolved" ||
        incident.feedback) && (
        <section>
          <h2>Resolution &amp; feedback</h2>
          <FeedbackForm
            incidentId={incident.id}
            existing={incident.feedback}
            onResolved={() => setReloadKey((k) => k + 1)}
          />
        </section>
      )}
    </div>
  );
}
