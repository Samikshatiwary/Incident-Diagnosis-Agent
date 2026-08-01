import hashlib
import hmac
import json
from unittest.mock import patch

from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from .models import AgentStep, Diagnosis, Incident, IncidentFeedback


# Submitting dispatches a Celery task; patch it so tests don't need a broker.
@patch("incidents.views.run_diagnosis_pipeline.delay")
class IncidentSubmitTests(APITestCase):
    def test_submit_creates_incident(self, mock_delay):
        url = reverse("incident-list-create")
        payload = {
            "raw_error": "TypeError: 'NoneType' object has no attribute 'id'",
            "service": "orders",
        }
        resp = self.client.post(url, payload, format="json")

        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Incident.objects.count(), 1)
        incident = Incident.objects.first()
        self.assertEqual(incident.service, "orders")
        self.assertEqual(incident.status, Incident.Status.RECEIVED)
        self.assertEqual(resp.data["poll_url"], f"/api/incidents/{incident.id}/")
        # The diagnosis pipeline must actually be dispatched for this incident.
        mock_delay.assert_called_once_with(incident.id)

    def test_submit_requires_raw_error(self, mock_delay):
        url = reverse("incident-list-create")
        resp = self.client.post(url, {"service": "orders"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        mock_delay.assert_not_called()

    def test_list_returns_paginated_compact_rows(self, mock_delay):
        Incident.objects.create(raw_error="boom", service="orders")
        url = reverse("incident-list-create")
        resp = self.client.get(url)

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        # Paginated envelope: {count, next, previous, results}.
        self.assertEqual(resp.data["count"], 1)
        self.assertIsNone(resp.data["next"])
        row = resp.data["results"][0]
        self.assertIn("step_count", row)
        self.assertEqual(row["step_count"], 0)
        self.assertIsNone(row["top_confidence"])

    def test_list_paginates_at_15(self, mock_delay):
        for _ in range(20):
            Incident.objects.create(raw_error="boom", service="orders")
        resp = self.client.get(reverse("incident-list-create"))
        self.assertEqual(resp.data["count"], 20)
        self.assertEqual(len(resp.data["results"]), 15)  # first page
        self.assertIsNotNone(resp.data["next"])

    def test_list_filters_by_status(self, mock_delay):
        Incident.objects.create(raw_error="a", status=Incident.Status.DIAGNOSED)
        Incident.objects.create(raw_error="b", status=Incident.Status.RESOLVED)
        Incident.objects.create(raw_error="c", status=Incident.Status.DIAGNOSED)

        resp = self.client.get(reverse("incident-list-create"), {"status": "resolved"})
        self.assertEqual(resp.data["count"], 1)
        self.assertEqual(resp.data["results"][0]["status"], "resolved")

        # Unknown status is ignored, not an error.
        resp = self.client.get(reverse("incident-list-create"), {"status": "bogus"})
        self.assertEqual(resp.data["count"], 3)

    def test_detail_returns_status_and_trail(self, mock_delay):
        incident = Incident.objects.create(raw_error="boom", service="orders")
        url = reverse("incident-detail", args=[incident.id])
        resp = self.client.get(url)

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["status"], Incident.Status.RECEIVED)
        self.assertEqual(resp.data["steps"], [])
        self.assertIsNone(resp.data["diagnosis"])
        self.assertIsNone(resp.data["feedback"])


@override_settings(WEBHOOK_SECRET="testsecret")
@patch("incidents.views.run_diagnosis_pipeline.delay")
class GenericWebhookTests(APITestCase):
    def _sign(self, body: bytes) -> str:
        return "sha256=" + hmac.new(b"testsecret", body, hashlib.sha256).hexdigest()

    def test_valid_signature_creates_incident(self, mock_delay):
        body = json.dumps({"raw_error": "KeyError: 'x'", "service": "billing"}).encode()
        resp = self.client.post(
            reverse("webhook-generic"),
            data=body,
            content_type="application/json",
            HTTP_X_SIGNATURE_256=self._sign(body),
        )
        self.assertEqual(resp.status_code, status.HTTP_202_ACCEPTED)
        incident = Incident.objects.get(pk=resp.data["id"])
        self.assertEqual(incident.source, "webhook")
        self.assertEqual(incident.service, "billing")
        mock_delay.assert_called_once_with(incident.id)

    def test_bad_signature_rejected(self, mock_delay):
        body = json.dumps({"raw_error": "boom"}).encode()
        resp = self.client.post(
            reverse("webhook-generic"),
            data=body,
            content_type="application/json",
            HTTP_X_SIGNATURE_256="sha256=deadbeef",
        )
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(Incident.objects.count(), 0)
        mock_delay.assert_not_called()

    def test_empty_error_unprocessable(self, mock_delay):
        body = json.dumps({"service": "billing"}).encode()
        resp = self.client.post(
            reverse("webhook-generic"),
            data=body,
            content_type="application/json",
            HTTP_X_SIGNATURE_256=self._sign(body),
        )
        self.assertEqual(resp.status_code, status.HTTP_422_UNPROCESSABLE_ENTITY)
        mock_delay.assert_not_called()


class AnalyticsTests(APITestCase):
    def test_recurrence_and_totals(self):
        sig = "AttributeError: NoneType has no attribute 'items' in orders.checkout"
        # Two incidents share one signature (recurring); a third is unique.
        for _ in range(2):
            inc = Incident.objects.create(raw_error="boom", service="orders",
                                          status=Incident.Status.DIAGNOSED)
            AgentStep.objects.create(incident=inc, agent_name="ingest", sequence=1,
                                     output={"error_signature": sig}, duration_ms=100)
        lone = Incident.objects.create(raw_error="x", service="payments",
                                       status=Incident.Status.DIAGNOSED)
        AgentStep.objects.create(incident=lone, agent_name="ingest", sequence=1,
                                 output={"error_signature": "unique sig"}, duration_ms=100)
        Diagnosis.objects.create(incident=lone, ranked_hypotheses=[], top_confidence=0.9)

        resp = self.client.get(reverse("analytics"))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        data = resp.data

        self.assertEqual(data["totals"]["incidents"], 3)
        # Only the twice-seen signature is "recurring".
        self.assertEqual(len(data["recurring"]), 1)
        self.assertEqual(data["recurring"][0]["count"], 2)
        self.assertEqual(data["recurring"][0]["signature"], sig)
        services = {r["service"]: r["count"] for r in data["by_service"]}
        self.assertEqual(services["orders"], 2)
        self.assertEqual(services["payments"], 1)


@patch("incidents.views.promote_feedback_to_kb.delay")
class IncidentFeedbackTests(APITestCase):
    def test_resolution_marks_resolved_and_promotes(self, mock_promote):
        incident = Incident.objects.create(raw_error="boom", service="orders")
        url = reverse("incident-feedback", args=[incident.id])
        payload = {
            "verdict": "correct",
            "actual_root_cause": "Cart was None after session expiry.",
            "actual_fix": "Guard against a missing cart before summing items.",
        }
        resp = self.client.post(url, payload, format="json")

        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        incident.refresh_from_db()
        self.assertEqual(incident.status, Incident.Status.RESOLVED)
        # A full resolution must be pushed to the knowledge base.
        mock_promote.assert_called_once()

    def test_verdict_only_does_not_promote(self, mock_promote):
        incident = Incident.objects.create(raw_error="boom", service="orders")
        url = reverse("incident-feedback", args=[incident.id])
        resp = self.client.post(url, {"verdict": "wrong"}, format="json")

        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        incident.refresh_from_db()
        # No root cause / fix => nothing to learn => no promotion, stays diagnosed-state.
        self.assertNotEqual(incident.status, Incident.Status.RESOLVED)
        mock_promote.assert_not_called()

    def test_resubmitting_feedback_updates_in_place(self, mock_promote):
        incident = Incident.objects.create(raw_error="boom", service="orders")
        url = reverse("incident-feedback", args=[incident.id])
        self.client.post(url, {"verdict": "partial"}, format="json")
        self.client.post(url, {"verdict": "correct"}, format="json")

        # OneToOne: re-submitting updates the same row rather than adding one.
        self.assertEqual(IncidentFeedback.objects.filter(incident=incident).count(), 1)
        incident.refresh_from_db()
        self.assertEqual(incident.feedback.verdict, "correct")
