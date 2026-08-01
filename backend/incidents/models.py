"""
Data model for the Incident Diagnosis Agent.

Four tables mirror the pipeline:
- Incident:            a submitted error/stack trace and its lifecycle status.
- AgentStep:           the reasoning trail — one row per agent, per incident.
- Diagnosis:           the final ranked root-cause output for an incident.
- HistoricalIncident:  past resolved incidents that seed the vector store.
"""
from django.db import models


class Incident(models.Model):
    """A single submitted production error / stack trace."""

    class Status(models.TextChoices):
        RECEIVED = "received", "Received"
        PROCESSING = "processing", "Processing"
        DIAGNOSED = "diagnosed", "Diagnosed"
        FAILED = "failed", "Failed"
        # Set once a human confirms the resolution via feedback.
        RESOLVED = "resolved", "Resolved"

    raw_error = models.TextField(help_text="The raw error message or stack trace as submitted.")
    service = models.CharField(max_length=255, blank=True, help_text="Service name, if known/parsed.")
    # Where this incident came from: manual submission, or an ingestion webhook.
    source = models.CharField(max_length=50, default="manual", db_index=True)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.RECEIVED, db_index=True
    )
    # Optional caller-provided timestamp of when the error occurred (vs. created_at = when we received it).
    occurred_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Incident #{self.pk} [{self.status}] {self.service or 'unknown'}"


class AgentStep(models.Model):
    """
    One agent's intermediate output within an incident's diagnosis run.

    This is the core explainability record: every agent logs its input and
    output here as it completes, not just the final diagnosis.
    """

    incident = models.ForeignKey(
        Incident, on_delete=models.CASCADE, related_name="steps"
    )
    agent_name = models.CharField(max_length=100, db_index=True)
    input = models.JSONField(default=dict, help_text="What this agent consumed.")
    output = models.JSONField(default=dict, help_text="Structured result this agent produced.")
    # Ordering within a run + basic observability.
    sequence = models.PositiveIntegerField(default=0, help_text="Position in the pipeline for this incident.")
    duration_ms = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["incident_id", "sequence", "created_at"]

    def __str__(self):
        return f"AgentStep(incident={self.incident_id}, agent={self.agent_name}, seq={self.sequence})"


class Diagnosis(models.Model):
    """The final synthesized diagnosis for an incident."""

    incident = models.OneToOneField(
        Incident, on_delete=models.CASCADE, related_name="diagnosis"
    )
    # Ranked list of hypotheses; each item roughly:
    #   {"root_cause": str, "confidence": float, "evidence": [...], "responsible_commit": str|null}
    ranked_hypotheses = models.JSONField(default=list)
    suggested_fix = models.TextField(blank=True)
    # Convenience: confidence of the top-ranked hypothesis (denormalized for querying/sorting).
    top_confidence = models.FloatField(null=True, blank=True)
    report_markdown = models.TextField(blank=True, help_text="Human-readable report from the Reporter agent.")
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Diagnosis(incident={self.incident_id}, top_confidence={self.top_confidence})"


class IncidentFeedback(models.Model):
    """
    A human's verdict on a diagnosis, plus what actually resolved the incident.

    This closes the loop: when an engineer records the real root cause and fix,
    that resolution is promoted into the historical knowledge base (Chroma), so
    future similar incidents retrieve a real prior fix instead of nothing. The
    Historical Incident agent gets better the more the system is used.
    """

    class Verdict(models.TextChoices):
        CORRECT = "correct", "Top diagnosis was correct"
        PARTIAL = "partial", "Partially correct"
        WRONG = "wrong", "Diagnosis was wrong"

    # One confirmed resolution per incident; re-submitting updates it.
    incident = models.OneToOneField(
        Incident, on_delete=models.CASCADE, related_name="feedback"
    )
    verdict = models.CharField(max_length=20, choices=Verdict.choices)
    actual_root_cause = models.TextField(
        blank=True, help_text="What actually went wrong (used to seed the knowledge base)."
    )
    actual_fix = models.TextField(
        blank=True, help_text="What actually fixed it (used to seed the knowledge base)."
    )
    responsible_commit = models.CharField(
        max_length=64, blank=True, help_text="The real culprit commit, if known."
    )
    resolved_by = models.CharField(max_length=255, blank=True)
    # True once this resolution has been embedded into the vector store.
    promoted_to_kb = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Feedback(incident={self.incident_id}, verdict={self.verdict})"

    @property
    def is_resolution(self) -> bool:
        """A resolution worth learning from needs both a root cause and a fix."""
        return bool(self.actual_root_cause.strip() and self.actual_fix.strip())


class HistoricalIncident(models.Model):
    """
    A past resolved incident used to seed the Chroma vector store, so the
    Historical Incident Agent can retrieve similar prior errors and their fixes.
    """

    error_signature = models.TextField(help_text="Normalized error signature used as the retrieval key.")
    service = models.CharField(max_length=255, blank=True)
    root_cause = models.TextField()
    fix_applied = models.TextField()
    tags = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"HistoricalIncident(#{self.pk}, {self.service or 'unknown'})"
