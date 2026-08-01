from django.urls import path

from .views import (
    AnalyticsView,
    GenericWebhookView,
    IncidentDetailView,
    IncidentFeedbackView,
    IncidentListCreateView,
    SentryWebhookView,
    incident_stream,
)

urlpatterns = [
    path("incidents/", IncidentListCreateView.as_view(), name="incident-list-create"),
    path("incidents/<int:pk>/", IncidentDetailView.as_view(), name="incident-detail"),
    path("incidents/<int:pk>/feedback/", IncidentFeedbackView.as_view(), name="incident-feedback"),
    path("incidents/<int:pk>/stream/", incident_stream, name="incident-stream"),
    path("analytics/", AnalyticsView.as_view(), name="analytics"),
    path("webhooks/generic/", GenericWebhookView.as_view(), name="webhook-generic"),
    path("webhooks/sentry/", SentryWebhookView.as_view(), name="webhook-sentry"),
]
