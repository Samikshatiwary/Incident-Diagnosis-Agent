from django.urls import path

from .views import IncidentDetailView, IncidentFeedbackView, IncidentListCreateView

urlpatterns = [
    path("incidents/", IncidentListCreateView.as_view(), name="incident-list-create"),
    path("incidents/<int:pk>/", IncidentDetailView.as_view(), name="incident-detail"),
    path("incidents/<int:pk>/feedback/", IncidentFeedbackView.as_view(), name="incident-feedback"),
]
