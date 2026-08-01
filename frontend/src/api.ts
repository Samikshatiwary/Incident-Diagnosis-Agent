// Thin fetch wrappers around the Django REST API.
// Requests go to /api/... and Vite's dev proxy forwards them to the backend.

import type {
  Analytics,
  Feedback,
  FeedbackPayload,
  Incident,
  IncidentRow,
  Paginated,
  SubmitPayload,
  SubmitResponse,
} from "./types";

const BASE = "/api";

async function handle<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = JSON.stringify(body);
    } catch {
      /* non-JSON error body; keep statusText */
    }
    throw new Error(`${res.status} ${detail}`);
  }
  return res.json() as Promise<T>;
}

export async function submitIncident(payload: SubmitPayload): Promise<SubmitResponse> {
  const res = await fetch(`${BASE}/incidents/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return handle<SubmitResponse>(res);
}

export async function getIncident(id: number): Promise<Incident> {
  const res = await fetch(`${BASE}/incidents/${id}/`);
  return handle<Incident>(res);
}

export async function listIncidents(page = 1, status = ""): Promise<Paginated<IncidentRow>> {
  const params = new URLSearchParams({ page: String(page) });
  if (status) params.set("status", status);
  const res = await fetch(`${BASE}/incidents/?${params}`);
  return handle<Paginated<IncidentRow>>(res);
}

export async function getAnalytics(): Promise<Analytics> {
  const res = await fetch(`${BASE}/analytics/`);
  return handle<Analytics>(res);
}

export interface FeedbackResponse extends Feedback {
  incident_status: string;
  kb_promotion_dispatched: boolean;
}

export async function submitFeedback(
  incidentId: number,
  payload: FeedbackPayload
): Promise<FeedbackResponse> {
  const res = await fetch(`${BASE}/incidents/${incidentId}/feedback/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  return handle<FeedbackResponse>(res);
}
