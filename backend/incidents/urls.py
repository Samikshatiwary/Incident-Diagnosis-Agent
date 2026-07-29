from django.urls import path

from .views import (
    IncidentDetailView,
    IncidentFeedbackView,
    IncidentListCreateView,
    incident_stream,
)

urlpatterns = [
    path("incidents/", IncidentListCreateView.as_view(), name="incident-list-create"),
    path("incidents/<int:pk>/", IncidentDetailView.as_view(), name="incident-detail"),
    path("incidents/<int:pk>/feedback/", IncidentFeedbackView.as_view(), name="incident-feedback"),
    path("incidents/<int:pk>/stream/", incident_stream, name="incident-stream"),
]
