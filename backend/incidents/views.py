"""
Week 1 API surface.

- POST /api/incidents/      submit an error -> saved to Postgres -> pipeline dispatched.
- GET  /api/incidents/<id>/ poll an incident: status + reasoning trail + diagnosis.

Submitting returns immediately; the LangGraph pipeline runs in a Celery worker
and the client polls the detail endpoint for results.
"""
from rest_framework import status
from rest_framework.generics import RetrieveAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from agents.tasks import run_diagnosis_pipeline

from .models import Incident
from .serializers import (
    IncidentDetailSerializer,
    IncidentListSerializer,
    IncidentSubmitSerializer,
)


class IncidentListCreateView(APIView):
    """GET: list incidents (compact rows).  POST: submit a new incident."""

    def get(self, request):
        incidents = (
            Incident.objects.all()
            .prefetch_related("steps")
            .select_related("diagnosis")
        )
        serializer = IncidentListSerializer(incidents, many=True)
        return Response(serializer.data)

    def post(self, request):
        serializer = IncidentSubmitSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        incident = Incident.objects.create(
            raw_error=serializer.validated_data["raw_error"],
            service=serializer.validated_data.get("service", ""),
            occurred_at=serializer.validated_data.get("occurred_at"),
            status=Incident.Status.RECEIVED,
        )

        # Hand off to the Celery worker; the API returns immediately and the
        # client polls the detail endpoint for the reasoning trail + diagnosis.
        run_diagnosis_pipeline.delay(incident.id)

        return Response(
            {
                "id": incident.id,
                "status": incident.status,
                "detail": "Incident received. Diagnosis pipeline dispatched.",
                "poll_url": f"/api/incidents/{incident.id}/",
            },
            status=status.HTTP_201_CREATED,
        )


class IncidentDetailView(RetrieveAPIView):
    """Poll an incident's status, reasoning trail, and diagnosis."""

    queryset = Incident.objects.all().prefetch_related("steps").select_related("diagnosis")
    serializer_class = IncidentDetailSerializer
