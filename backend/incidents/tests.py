from unittest.mock import patch

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Incident, IncidentFeedback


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

    def test_list_returns_compact_rows(self, mock_delay):
        Incident.objects.create(raw_error="boom", service="orders")
        url = reverse("incident-list-create")
        resp = self.client.get(url)

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(resp.data), 1)
        row = resp.data[0]
        self.assertIn("step_count", row)
        self.assertEqual(row["step_count"], 0)
        self.assertIsNone(row["top_confidence"])

    def test_detail_returns_status_and_trail(self, mock_delay):
        incident = Incident.objects.create(raw_error="boom", service="orders")
        url = reverse("incident-detail", args=[incident.id])
        resp = self.client.get(url)

        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data["status"], Incident.Status.RECEIVED)
        self.assertEqual(resp.data["steps"], [])
        self.assertIsNone(resp.data["diagnosis"])
        self.assertIsNone(resp.data["feedback"])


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
