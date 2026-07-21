"""
Celery task that runs the diagnosis pipeline for one incident.

The API returns immediately after dispatching this; the worker does the slow
work (LLM calls, git queries, vector search) in the background.
"""
import logging as stdlib_logging

from celery import shared_task

from agents.graph import build_graph
from incidents.models import Diagnosis, Incident

logger = stdlib_logging.getLogger(__name__)


@shared_task(name="agents.run_diagnosis_pipeline")
def run_diagnosis_pipeline(incident_id: int) -> dict:
    """Run the 6-agent pipeline and persist the resulting Diagnosis."""
    incident = Incident.objects.get(pk=incident_id)

    incident.status = Incident.Status.PROCESSING
    incident.save(update_fields=["status", "updated_at"])

    try:
        graph = build_graph()
        final_state = graph.invoke(
            {
                "incident_id": incident.id,
                "raw_error": incident.raw_error,
                "service": incident.service,
            }
        )
    except Exception:
        # Mark the incident failed so the UI reflects reality, then re-raise so
        # the failure shows up in Celery's logs rather than being swallowed.
        incident.status = Incident.Status.FAILED
        incident.save(update_fields=["status", "updated_at"])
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

    return {"incident_id": incident.id, "hypotheses": len(hypotheses)}
