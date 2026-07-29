from django.contrib import admin

from .models import AgentStep, Diagnosis, HistoricalIncident, Incident, IncidentFeedback


class AgentStepInline(admin.TabularInline):
    model = AgentStep
    extra = 0
    fields = ("sequence", "agent_name", "duration_ms", "created_at")
    readonly_fields = ("created_at",)


@admin.register(Incident)
class IncidentAdmin(admin.ModelAdmin):
    list_display = ("id", "service", "status", "created_at")
    list_filter = ("status", "service")
    search_fields = ("raw_error", "service")
    inlines = [AgentStepInline]


@admin.register(AgentStep)
class AgentStepAdmin(admin.ModelAdmin):
    list_display = ("id", "incident", "agent_name", "sequence", "created_at")
    list_filter = ("agent_name",)


@admin.register(Diagnosis)
class DiagnosisAdmin(admin.ModelAdmin):
    list_display = ("id", "incident", "top_confidence", "created_at")


@admin.register(HistoricalIncident)
class HistoricalIncidentAdmin(admin.ModelAdmin):
    list_display = ("id", "service", "error_signature", "created_at")
    search_fields = ("error_signature", "root_cause", "service")


@admin.register(IncidentFeedback)
class IncidentFeedbackAdmin(admin.ModelAdmin):
    list_display = ("id", "incident", "verdict", "promoted_to_kb", "created_at")
    list_filter = ("verdict", "promoted_to_kb")
