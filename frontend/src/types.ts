// Types mirror the Django REST serializers in backend/incidents/serializers.py.
// Keep these in sync when the serializers change.

export type IncidentStatus =
  | "received"
  | "processing"
  | "diagnosed"
  | "failed"
  | "resolved";

export type FeedbackVerdict = "correct" | "partial" | "wrong";

export interface Feedback {
  verdict: FeedbackVerdict;
  actual_root_cause: string;
  actual_fix: string;
  responsible_commit: string;
  resolved_by: string;
  promoted_to_kb: boolean;
  created_at: string;
  updated_at: string;
}

export interface FeedbackPayload {
  verdict: FeedbackVerdict;
  actual_root_cause?: string;
  actual_fix?: string;
  responsible_commit?: string;
  resolved_by?: string;
}

export interface AgentStep {
  agent_name: string;
  sequence: number;
  input: Record<string, unknown>;
  output: Record<string, unknown>;
  duration_ms: number | null;
  created_at: string;
}

export interface Hypothesis {
  root_cause: string;
  confidence: number;
  evidence?: unknown[];
  responsible_commit?: string | null;
}

export interface Diagnosis {
  ranked_hypotheses: Hypothesis[];
  suggested_fix: string;
  top_confidence: number | null;
  report_markdown: string;
  created_at: string;
}

export interface Incident {
  id: number;
  raw_error: string;
  service: string;
  status: IncidentStatus;
  source: string;
  occurred_at: string | null;
  created_at: string;
  updated_at: string;
  steps: AgentStep[];
  diagnosis: Diagnosis | null;
  feedback: Feedback | null;
}

// GET /api/analytics/ (see incidents/analytics.py).
export interface Analytics {
  totals: { incidents: number; resolved: number; resolution_rate: number };
  by_status: Record<string, number>;
  by_service: { service: string; count: number }[];
  mean_confidence: number | null;
  avg_pipeline_ms: number;
  agent_timings: { agent: string; avg_ms: number; runs: number }[];
  recurring: { signature: string; count: number; last_seen: string | null }[];
}

// DRF page envelope.
export interface Paginated<T> {
  count: number;
  next: string | null;
  previous: string | null;
  results: T[];
}

// Compact row from GET /api/incidents/ (see IncidentListSerializer).
export interface IncidentRow {
  id: number;
  service: string;
  status: IncidentStatus;
  source: string;
  created_at: string;
  step_count: number;
  top_confidence: number | null;
}

// Response shape from POST /api/incidents/ (see IncidentListCreateView).
export interface SubmitResponse {
  id: number;
  status: IncidentStatus;
  detail: string;
  poll_url: string;
}

export interface SubmitPayload {
  raw_error: string;
  service?: string;
  occurred_at?: string | null;
}
