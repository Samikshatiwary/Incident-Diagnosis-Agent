from rest_framework import serializers

from .models import AgentStep, Diagnosis, Incident, IncidentFeedback


class IncidentSubmitSerializer(serializers.Serializer):
    """Input for submitting a new incident."""

    raw_error = serializers.CharField(help_text="The raw error message or stack trace.")
    service = serializers.CharField(required=False, allow_blank=True, default="")
    occurred_at = serializers.DateTimeField(required=False, allow_null=True)


class IncidentListSerializer(serializers.ModelSerializer):
    """Compact incident row for the dashboard list (no reasoning trail)."""

    step_count = serializers.IntegerField(source="steps.count", read_only=True)
    top_confidence = serializers.FloatField(
        source="diagnosis.top_confidence", read_only=True, default=None
    )

    class Meta:
        model = Incident
        fields = [
            "id",
            "service",
            "status",
            "source",
            "created_at",
            "step_count",
            "top_confidence",
        ]


class AgentStepSerializer(serializers.ModelSerializer):
    class Meta:
        model = AgentStep
        fields = ["agent_name", "sequence", "input", "output", "duration_ms", "created_at"]


class DiagnosisSerializer(serializers.ModelSerializer):
    class Meta:
        model = Diagnosis
        fields = [
            "ranked_hypotheses",
            "suggested_fix",
            "top_confidence",
            "report_markdown",
            "created_at",
        ]


class FeedbackSerializer(serializers.ModelSerializer):
    """Read/write serializer for a resolution recorded against an incident."""

    class Meta:
        model = IncidentFeedback
        fields = [
            "verdict",
            "actual_root_cause",
            "actual_fix",
            "responsible_commit",
            "resolved_by",
            "promoted_to_kb",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["promoted_to_kb", "created_at", "updated_at"]


class IncidentDetailSerializer(serializers.ModelSerializer):
    """Full incident view: status, the reasoning trail, diagnosis, and feedback."""

    steps = AgentStepSerializer(many=True, read_only=True)
    diagnosis = DiagnosisSerializer(read_only=True)
    feedback = FeedbackSerializer(read_only=True)

    class Meta:
        model = Incident
        fields = [
            "id",
            "raw_error",
            "service",
            "status",
            "source",
            "occurred_at",
            "created_at",
            "updated_at",
            "steps",
            "diagnosis",
            "feedback",
        ]
