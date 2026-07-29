"""
Celery task that runs the diagnosis pipeline for one incident.

The API returns immediately after dispatching this; the worker does the slow
work (LLM calls, git queries, vector search) in the background.
"""
import logging as stdlib_logging

from celery import shared_task

from agents import events
from agents.graph import build_graph
from incidents.models import Diagnosis, HistoricalIncident, Incident, IncidentFeedback

logger = stdlib_logging.getLogger(__name__)


@shared_task(name="agents.run_diagnosis_pipeline")
def run_diagnosis_pipeline(incident_id: int) -> dict:
    """Run the 6-agent pipeline and persist the resulting Diagnosis."""
    incident = Incident.objects.get(pk=incident_id)

    incident.status = Incident.Status.PROCESSING
    incident.save(update_fields=["status", "updated_at"])
    events.publish(incident_id, "pipeline_started")

    try:
        graph = build_graph()
        final_state = graph.invoke(
            {
                "incident_id": incident.id,
                "raw_error": incident.raw_error,
                "service": incident.service,
            }
        )
    except Exception as exc:
        # Mark the incident failed so the UI reflects reality, then re-raise so
        # the failure shows up in Celery's logs rather than being swallowed.
        incident.status = Incident.Status.FAILED
        incident.save(update_fields=["status", "updated_at"])
        events.publish(incident_id, "pipeline_failed", error=f"{type(exc).__name__}: {exc}")
        logger.exception("Diagnosis pipeline failed for incident %s", incident_id)
        raise

    diagnosis_out = final_state.get("diagnosis", {}) or {}
    report_out = final_state.get("report", {}) or {}
    hypotheses = diagnosis_out.get("ranked_hypotheses", []) or []
    top_confidence = hypotheses[0].get("confidence") if hypotheses else None

    # The Incident->Diagnosis relation is OneToOne, so re-running a diagnosis
    # updates the existing row instead of erroring.
    Diagnosis.objects.update_or_create(
        incident=incident,
        defaults={
            "ranked_hypotheses": hypotheses,
            "suggested_fix": diagnosis_out.get("suggested_fix", "") or "",
            "top_confidence": top_confidence,
            "report_markdown": report_out.get("report_markdown", "") or "",
        },
    )

    # If the parser identified a service and the submitter didn't, fill it in.
    parsed_service = (final_state.get("parsed") or {}).get("service")
    if parsed_service and parsed_service != "unknown" and not incident.service:
        incident.service = parsed_service

    incident.status = Incident.Status.DIAGNOSED
    incident.save(update_fields=["status", "service", "updated_at"])
    events.publish(
        incident_id,
        "pipeline_completed",
        status=incident.status,
        top_confidence=top_confidence,
        hypotheses=len(hypotheses),
    )

    return {"incident_id": incident.id, "hypotheses": len(hypotheses)}


def _error_signature_for(incident: Incident) -> str:
    """Reuse the Ingest agent's normalized signature; fall back to the raw error."""
    ingest_step = (
        incident.steps.filter(agent_name="ingest").order_by("-created_at").first()
    )
    if ingest_step:
        signature = (ingest_step.output or {}).get("error_signature")
        if signature:
            return signature
    return incident.raw_error.strip().splitlines()[-1][:200] if incident.raw_error else "unknown error"


@shared_task(name="agents.promote_feedback_to_kb")
def promote_feedback_to_kb(feedback_id: int) -> dict:
    """
    Fold a confirmed resolution into the historical knowledge base.

    Writes a HistoricalIncident row (Postgres) and upserts the same entry into
    Chroma, so future similar incidents retrieve this real fix. Idempotent: keyed
    on a stable id per incident, so re-submitting feedback updates in place.
    """
    from agents import vectorstore  # local import: Chroma is optional at import time

    feedback = IncidentFeedback.objects.select_related("incident").get(pk=feedback_id)
    incident = feedback.incident

    if not feedback.is_resolution:
        logger.info("Feedback %s has no root cause + fix; not promoting.", feedback_id)
        return {"promoted": False, "reason": "not a resolution"}

    signature = _error_signature_for(incident)
    entry = {
        "id": f"fb-{incident.id}",
        "error_signature": signature,
        "service": incident.service or "unknown",
        "root_cause": feedback.actual_root_cause.strip(),
        "fix_applied": feedback.actual_fix.strip(),
        "tags": ["feedback", feedback.verdict],
        "source": "feedback",
    }

    # Postgres mirror, so the two stores stay in sync.
    HistoricalIncident.objects.update_or_create(
        error_signature=signature,
        defaults={
            "service": entry["service"],
            "root_cause": entry["root_cause"],
            "fix_applied": entry["fix_applied"],
            "tags": entry["tags"],
        },
    )

    try:
        vectorstore.upsert_incident(entry)
    except vectorstore.VectorStoreUnavailable as exc:
        # Leave promoted_to_kb False so it can be retried once Chroma is up.
        logger.warning("Could not promote feedback %s to Chroma: %s", feedback_id, exc)
        return {"promoted": False, "reason": str(exc)}

    feedback.promoted_to_kb = True
    feedback.save(update_fields=["promoted_to_kb", "updated_at"])
    logger.info("Promoted feedback %s to knowledge base (signature: %s)", feedback_id, signature)
    return {"promoted": True, "signature": signature}
