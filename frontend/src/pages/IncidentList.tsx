import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { listIncidents } from "../api";
import type { IncidentRow } from "../types";
import StatusBadge from "../components/StatusBadge";

export default function IncidentList() {
  const [rows, setRows] = useState<IncidentRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    listIncidents()
      .then(setRows)
      .catch((e: Error) => setError(e.message));
  }, []);

  if (error) return <div className="error">Failed to load incidents: {error}</div>;
  if (!rows) return <div className="muted">Loading…</div>;

  if (rows.length === 0) {
    return (
      <div className="empty">
        <p>No incidents yet.</p>
        <Link to="/submit" className="btn btn-primary">
          Submit the first one
        </Link>
      </div>
    );
  }

  return (
    <div>
      <h1>Incidents</h1>
      <table className="table">
        <thead>
          <tr>
            <th>#</th>
            <th>Service</th>
            <th>Status</th>
            <th>Steps</th>
            <th>Top confidence</th>
            <th>Created</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td>
                <Link to={`/incidents/${r.id}`}>{r.id}</Link>
              </td>
              <td>{r.service || <span className="muted">unknown</span>}</td>
              <td>
                <StatusBadge status={r.status} />
              </td>
              <td>{r.step_count}</td>
              <td>
                {r.top_confidence != null ? (
                  `${Math.round(r.top_confidence * 100)}%`
                ) : (
                  <span className="muted">—</span>
                )}
              </td>
              <td className="muted">{new Date(r.created_at).toLocaleString()}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
