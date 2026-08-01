import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { getIncident } from "../api";
import type { Incident } from "../types";
import StatusBadge from "../components/StatusBadge";
import AgentTrail from "../components/AgentTrail";
import DiagnosisPanel from "../components/DiagnosisPanel";
import FeedbackForm from "../components/FeedbackForm";
import LiveProgress, { LiveState } from "../components/LiveProgress";

// Progress arrives live over SSE; polling is the fallback that also loads the
// full step outputs + diagnosis once the pipeline finishes.
const POLL_MS = 3000;
const ACTIVE = new Set(["received", "processing"]);

export default function IncidentDetail() {
  const { id } = useParams();
  const incidentId = Number(id);
  const [incident, setIncident] = useState<Incident | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [reloadKey, setReloadKey] = useState(0);
  const [live, setLive] = useState<LiveState>({});
  const timer = useRef<number | undefined>(undefined);

  // Live pipeline progress via Server-Sent Events. Pure enhancement — the poll
  // above still finishes the job if the stream drops.
  useEffect(() => {
    const source = new EventSource(`/api/incidents/${incidentId}/stream/`);

    source.onmessage = (e) => {
      const evt = JSON.parse(e.data);
      switch (evt.type) {
        case "snapshot": {
          const seeded: LiveState = {};
          for (const s of evt.steps ?? []) {
            seeded[s.agent] = { status: "done", duration_ms: s.duration_ms };
          }
          setLive(seeded);
          break;
        }
        case "agent_started":
          setLive((prev) => ({ ...prev, [evt.agent]: { status: "running" } }));
          break;
        case "agent_completed":
          setLive((prev) => ({
            ...prev,
            [evt.agent]: { status: "done", duration_ms: evt.duration_ms },
          }));
          break;
        case "pipeline_completed":
        case "pipeline_failed":
          source.close();
          setReloadKey((k) => k + 1); // pull full outputs + diagnosis
          break;
      }
    };

    // On error, close and let polling take over.
    source.onerror = () => source.close();

    return () => source.close();
  }, [incidentId]);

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
  if (!incident)
    return (
      <div>
        <div className="skeleton skel-line" style={{ width: "30%", height: 26 }} />
        <div className="skeleton skel-block" />
        <div className="skeleton skel-block" />
      </div>
    );

  return (
    <div className="detail">
      <Link to="/" className="back-link">
        ← All incidents
      </Link>

      <div className="detail-head">
        <h1>Incident #{incident.id}</h1>
        <StatusBadge status={incident.status} />
      </div>
      <div className="detail-meta">
        {incident.service || "unknown service"} ·{" "}
        {new Date(incident.created_at).toLocaleString()}
        {incident.source && incident.source !== "manual" && (
          <span className="source-tag">via {incident.source}</span>
        )}
      </div>

      <section>
        <h2>Raw error</h2>
        <pre className="code">{incident.raw_error}</pre>
      </section>

      <section>
        <h2>Reasoning trail</h2>
        {ACTIVE.has(incident.status) ? (
          <LiveProgress live={live} />
        ) : (
          <AgentTrail steps={incident.steps} status={incident.status} />
        )}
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
