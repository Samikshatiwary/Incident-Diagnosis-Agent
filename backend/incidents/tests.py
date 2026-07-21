from unittest.mock import patch

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Incident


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
