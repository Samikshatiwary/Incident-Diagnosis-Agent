"""
Operational analytics over the incident history.

All aggregation happens in the database (values/annotate), not in Python loops
over every row, so this stays cheap as the incident count grows. Recurrence is
keyed on the Ingest agent's normalized error_signature — the same signature the
Historical Incident agent searches on — so "recurring" here means "the pipeline
saw the same failure fingerprint again", not merely identical raw text.
"""
from django.db.models import Avg, Count, Max, Sum

from .models import AgentStep, Diagnosis, Incident

TOP_RECURRING = 10


def _by_service(incidents) -> list[dict]:
    counts: dict[str, int] = {}
    for row in incidents.values("service").annotate(n=Count("id")):
        key = row["service"] or "unknown"
        counts[key] = counts.get(key, 0) + row["n"]
    return sorted(
        ({"service": k, "count": v} for k, v in counts.items()),
        key=lambda r: r["count"],
        reverse=True,
    )


def _avg_pipeline_ms() -> int:
    """Mean total wall-time per incident = mean of (sum of its agent-step durations)."""
    per_incident = (
        AgentStep.objects.values("incident_id")
        .annotate(total=Sum("duration_ms"))
        .values_list("total", flat=True)
    )
    totals = [t for t in per_incident if t]
    return round(sum(totals) / len(totals)) if totals else 0


def _recurring() -> list[dict]:
    rows = (
        AgentStep.objects.filter(agent_name="ingest")
        .exclude(output__error_signature__isnull=True)
        .exclude(output__error_signature="")
        .values("output__error_signature")
        .annotate(
            count=Count("incident_id", distinct=True),
            last_seen=Max("incident__created_at"),
        )
        .filter(count__gte=2)  # "recurring" = seen at least twice
        .order_by("-count", "-last_seen")[:TOP_RECURRING]
    )
    return [
        {
            "signature": r["output__error_signature"],
            "count": r["count"],
            "last_seen": r["last_seen"],
        }
        for r in rows
    ]


def compute_analytics() -> dict:
    incidents = Incident.objects.all()
    total = incidents.count()
    resolved = incidents.filter(status=Incident.Status.RESOLVED).count()

    status_counts = {
        row["status"]: row["n"] for row in incidents.values("status").annotate(n=Count("id"))
    }

    agent_timings = [
        {
            "agent": row["agent_name"],
            "avg_ms": round(row["avg"] or 0),
            "runs": row["n"],
        }
        for row in AgentStep.objects.values("agent_name")
        .annotate(avg=Avg("duration_ms"), n=Count("id"))
        .order_by("agent_name")
    ]

    mean_confidence = Diagnosis.objects.exclude(top_confidence__isnull=True).aggregate(
        avg=Avg("top_confidence")
    )["avg"]

    return {
        "totals": {
            "incidents": total,
            "resolved": resolved,
            "resolution_rate": round(resolved / total, 3) if total else 0,
        },
        "by_status": status_counts,
        "by_service": _by_service(incidents),
        "mean_confidence": round(mean_confidence, 3) if mean_confidence is not None else None,
        "avg_pipeline_ms": _avg_pipeline_ms(),
        "agent_timings": agent_timings,
        "recurring": _recurring(),
    }
