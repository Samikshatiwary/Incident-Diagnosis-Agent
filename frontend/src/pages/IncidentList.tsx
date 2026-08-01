import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { getAnalytics, listIncidents } from "../api";
import type { Analytics, IncidentRow, Paginated } from "../types";
import StatusBadge from "../components/StatusBadge";
import MetricsStrip from "../components/MetricsStrip";
import { timeAgo } from "../utils";

const PAGE_SIZE = 15;

const STATUS_OPTIONS: { value: string; label: string }[] = [
  { value: "", label: "All statuses" },
  { value: "diagnosed", label: "Diagnosed" },
  { value: "resolved", label: "Resolved" },
  { value: "failed", label: "Failed" },
  { value: "processing", label: "Processing" },
  { value: "received", label: "Received" },
];

function ConfCell({ value }: { value: number | null }) {
  if (value == null) return <span className="muted">—</span>;
  const pct = Math.round(value * 100);
  const level = value >= 0.7 ? "conf-high" : value >= 0.4 ? "conf-mid" : "conf-low";
  return (
    <span className="mini-conf">
      <span className="mini-track">
        <span className={`mini-fill ${level}`} style={{ width: `${Math.max(4, pct)}%` }} />
      </span>
      <span className="mono">{pct}%</span>
    </span>
  );
}

export default function IncidentList() {
  const [data, setData] = useState<Paginated<IncidentRow> | null>(null);
  const [stats, setStats] = useState<Analytics | null>(null);
  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setData(null);
    listIncidents(page, statusFilter)
      .then(setData)
      .catch((e: Error) => setError(e.message));
  }, [page, statusFilter]);

  useEffect(() => {
    getAnalytics()
      .then(setStats)
      .catch(() => setStats(null));
  }, []);

  if (error) return <div className="error">Failed to load incidents: {error}</div>;

  const totalPages = data ? Math.max(1, Math.ceil(data.count / PAGE_SIZE)) : 1;

  return (
    <div>
      <div className="page-head">
        <h1>Incidents</h1>
        {data && <span className="page-count mono">{data.count}</span>}
        <select
          className="status-filter"
          value={statusFilter}
          onChange={(e) => {
            setPage(1); // a new filter resets to the first page
            setStatusFilter(e.target.value);
          }}
        >
          {STATUS_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
      </div>

      <MetricsStrip stats={stats} />

      {!data ? (
        <div className="table-wrap" style={{ marginTop: "1rem" }}>
          <div className="skeleton skel-block" style={{ margin: "0.5rem", height: 160 }} />
        </div>
      ) : data.count === 0 ? (
        <div className="empty" style={{ marginTop: "1rem" }}>
          {statusFilter ? (
            <p>No incidents with status “{statusFilter}”.</p>
          ) : (
            <>
              <p>No incidents yet.</p>
              <Link to="/submit" className="btn btn-primary">
                Submit the first one
              </Link>
            </>
          )}
        </div>
      ) : (
        <>
          <div className="table-wrap dense" style={{ marginTop: "1rem" }}>
            <table className="table">
              <thead>
                <tr>
                  <th>ID</th>
                  <th>Service</th>
                  <th>Status</th>
                  <th className="col-num">Steps</th>
                  <th>Confidence</th>
                  <th className="col-num">Age</th>
                </tr>
              </thead>
              <tbody>
                {data.results.map((r) => (
                  <tr key={r.id}>
                    <td>
                      <Link to={`/incidents/${r.id}`} className="id-pill mono">
                        #{r.id}
                      </Link>
                    </td>
                    <td>
                      {r.service || <span className="muted">unknown</span>}
                      {r.source && r.source !== "manual" && (
                        <span className="source-tag">{r.source}</span>
                      )}
                    </td>
                    <td>
                      <StatusBadge status={r.status} />
                    </td>
                    <td className="col-num mono">{r.step_count}</td>
                    <td>
                      <ConfCell value={r.top_confidence} />
                    </td>
                    <td className="col-num mono muted">{timeAgo(r.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="pager">
            <button
              className="btn"
              disabled={!data.previous}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              ← Prev
            </button>
            <span className="pager-info mono">
              Page {page} / {totalPages}
            </span>
            <button className="btn" disabled={!data.next} onClick={() => setPage((p) => p + 1)}>
              Next →
            </button>
          </div>
        </>
      )}
    </div>
  );
}
