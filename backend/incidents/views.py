"""
Week 1 API surface.

- POST /api/incidents/      submit an error -> saved to Postgres -> pipeline dispatched.
- GET  /api/incidents/<id>/ poll an incident: status + reasoning trail + diagnosis.

Submitting returns immediately; the LangGraph pipeline runs in a Celery worker
and the client polls the detail endpoint for results.
"""
import json
import time

from django.conf import settings
from django.http import StreamingHttpResponse
from rest_framework import status
from rest_framework.generics import RetrieveAPIView
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from agents import events
from agents.tasks import promote_feedback_to_kb, run_diagnosis_pipeline

from . import webhooks
from .analytics import compute_analytics
from .models import Incident, IncidentFeedback
from .serializers import (
    FeedbackSerializer,
    IncidentDetailSerializer,
    IncidentListSerializer,
    IncidentSubmitSerializer,
)


class IncidentListPagination(PageNumberPagination):
    """15 incidents per page; clients may request up to 100 via ?page_size=."""

    page_size = 15
    page_size_query_param = "page_size"
    max_page_size = 100


class IncidentListCreateView(APIView):
    """GET: list incidents (paginated compact rows).  POST: submit a new incident."""

    def get(self, request):
        incidents = (
            Incident.objects.all()
            .prefetch_related("steps")
            .select_related("diagnosis")
        )
        # Optional ?status= filter; ignore unknown values rather than erroring.
        status_filter = request.query_params.get("status")
        valid_statuses = {choice[0] for choice in Incident.Status.choices}
        if status_filter in valid_statuses:
            incidents = incidents.filter(status=status_filter)

        paginator = IncidentListPagination()
        page = paginator.paginate_queryset(incidents, request, view=self)
        serializer = IncidentListSerializer(page, many=True)
        # Returns {count, next, previous, results}.
        return paginator.get_paginated_response(serializer.data)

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

    queryset = (
        Incident.objects.all()
        .prefetch_related("steps")
        .select_related("diagnosis", "feedback")
    )
    serializer_class = IncidentDetailSerializer


class AnalyticsView(APIView):
    """Aggregated operational metrics + recurring-error detection for the dashboard."""

    def get(self, request):
        return Response(compute_analytics())


def _ingest_incident(raw_error: str, service: str, source: str):
    """Create an incident from a webhook and dispatch the pipeline."""
    incident = Incident.objects.create(
        raw_error=raw_error,
        service=service,
        source=source,
        status=Incident.Status.RECEIVED,
    )
    run_diagnosis_pipeline.delay(incident.id)
    return incident


class _SignedWebhookView(APIView):
    """
    Base for signature-verified ingestion webhooks.

    Reads the RAW body for HMAC verification (never request.data — the signature
    is over the exact bytes sent). Subclasses set the secret, signature header,
    and normalizer.
    """

    secret_setting: str = ""
    signature_header: str = ""
    signature_prefix: str = ""
    source: str = "webhook"

    def normalize(self, payload: dict) -> dict:  # pragma: no cover - overridden
        raise NotImplementedError

    def post(self, request):
        secret = getattr(settings, self.secret_setting, "")
        if not secret:
            return Response(
                {"detail": f"{self.source} webhook is not configured."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        body = request.body  # raw bytes; do NOT touch request.data first
        provided = request.headers.get(self.signature_header)
        if not webhooks.valid_signature(secret, body, provided, prefix=self.signature_prefix):
            return Response({"detail": "Invalid signature."}, status=status.HTTP_401_UNAUTHORIZED)

        try:
            payload = json.loads(body or b"{}")
        except json.JSONDecodeError:
            return Response({"detail": "Body is not valid JSON."}, status=status.HTTP_400_BAD_REQUEST)

        normalized = self.normalize(payload)
        if not normalized.get("raw_error"):
            return Response(
                {"detail": "Could not extract an error from the payload."},
                status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        incident = _ingest_incident(normalized["raw_error"], normalized.get("service", ""), self.source)
        return Response(
            {"id": incident.id, "status": incident.status, "source": incident.source},
            status=status.HTTP_202_ACCEPTED,
        )


class GenericWebhookView(_SignedWebhookView):
    """POST /api/webhooks/generic/ — provider-agnostic {raw_error, service}."""

    secret_setting = "WEBHOOK_SECRET"
    signature_header = "X-Signature-256"
    signature_prefix = "sha256="
    source = "webhook"

    def normalize(self, payload):
        return webhooks.normalize_generic(payload)


class SentryWebhookView(_SignedWebhookView):
    """POST /api/webhooks/sentry/ — reconstructs a traceback from a Sentry event."""

    secret_setting = "SENTRY_WEBHOOK_SECRET"
    signature_header = "Sentry-Hook-Signature"
    source = "sentry"

    def normalize(self, payload):
        return webhooks.normalize_sentry(payload)


STREAM_TIMEOUT_SECONDS = 180
STREAM_HEARTBEAT_SECONDS = 5
_TERMINAL_STATUSES = {
    Incident.Status.DIAGNOSED,
    Incident.Status.FAILED,
    Incident.Status.RESOLVED,
}


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload)}\n\n"


def incident_stream(request, pk):
    """
    Server-Sent Events stream of an incident's pipeline progress.

    Plain Django view (not DRF) so the streaming response bypasses content
    negotiation. Relays agent_started / agent_completed / pipeline_* events
    published to Redis by the worker. Sends a snapshot of already-completed
    steps first, so a client that connects mid-run still sees prior progress.
    """

    def event_stream():
        pubsub = events.client().pubsub()
        pubsub.subscribe(events.channel(int(pk)))
        try:
            try:
                incident = Incident.objects.prefetch_related("steps").get(pk=pk)
            except Incident.DoesNotExist:
                yield _sse({"type": "error", "detail": "Incident not found."})
                return

            # Snapshot: steps that already finished before this client connected.
            yield _sse(
                {
                    "type": "snapshot",
                    "status": incident.status,
                    "steps": [
                        {"agent": s.agent_name, "sequence": s.sequence, "duration_ms": s.duration_ms}
                        for s in incident.steps.all()
                    ],
                }
            )
            # Already finished? Tell the client and stop — nothing left to stream.
            if incident.status in _TERMINAL_STATUSES:
                yield _sse({"type": "pipeline_completed", "status": incident.status})
                return

            deadline = time.monotonic() + STREAM_TIMEOUT_SECONDS
            while time.monotonic() < deadline:
                message = pubsub.get_message(
                    ignore_subscribe_messages=True, timeout=STREAM_HEARTBEAT_SECONDS
                )
                if message is None:
                    yield ": keepalive\n\n"  # comment line keeps the connection open
                    continue
                data = message["data"]
                yield f"data: {data}\n\n"
                try:
                    event_type = json.loads(data).get("type")
                except (json.JSONDecodeError, TypeError):
                    continue
                if event_type in ("pipeline_completed", "pipeline_failed"):
                    return
        finally:
            try:
                pubsub.close()
            except Exception:  # noqa: BLE001 - closing best-effort
                pass

    response = StreamingHttpResponse(event_stream(), content_type="text/event-stream")
    response["Cache-Control"] = "no-cache"
    response["X-Accel-Buffering"] = "no"  # disable proxy buffering (nginx)
    return response


class IncidentFeedbackView(APIView):
    """
    Record a human resolution for an incident, closing the feedback loop.

    POST creates or updates the feedback (one resolution per incident). When the
    feedback includes a real root cause and fix, it is promoted into the vector
    knowledge base so future similar incidents can retrieve it.
    """

    def post(self, request, pk):
        try:
            incident = Incident.objects.get(pk=pk)
        except Incident.DoesNotExist:
            return Response({"detail": "Incident not found."}, status=status.HTTP_404_NOT_FOUND)

        serializer = FeedbackSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        feedback, _created = IncidentFeedback.objects.update_or_create(
            incident=incident,
            defaults=serializer.validated_data,
        )

        # A confirmed resolution marks the incident resolved and seeds the KB.
        promoted = False
        if feedback.is_resolution:
            incident.status = Incident.Status.RESOLVED
            incident.save(update_fields=["status", "updated_at"])
            promote_feedback_to_kb.delay(feedback.id)
            promoted = True

        return Response(
            {
                **FeedbackSerializer(feedback).data,
                "incident_status": incident.status,
                "kb_promotion_dispatched": promoted,
            },
            status=status.HTTP_201_CREATED,
        )
