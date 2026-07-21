import type { IncidentStatus } from "../types";

const LABELS: Record<IncidentStatus, string> = {
  received: "Received",
  processing: "Processing",
  diagnosed: "Diagnosed",
  failed: "Failed",
};

export default function StatusBadge({ status }: { status: IncidentStatus }) {
  return <span className={`badge badge-${status}`}>{LABELS[status]}</span>;
}
