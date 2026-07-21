"""
Celery app for the Incident Diagnosis Agent.

WEEK 2: this wires Celery to Redis and autodiscovers tasks (the LangGraph
pipeline runs inside a task here). It is committed now so the structure is
visible, but Celery is only exercised starting Week 2.

To activate in Week 2, add to incident_agent/__init__.py:

    from .celery import app as celery_app
    __all__ = ("celery_app",)
"""
import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "incident_agent.settings")

app = Celery("incident_agent")
app.config_from_object("django.conf:settings", namespace="CELERY")
# Keep retry-on-startup behaviour explicit (silences a Celery 6.0 deprecation warning).
app.conf.broker_connection_retry_on_startup = True
app.autodiscover_tasks()


@app.task(bind=True)
def debug_task(self):
    print(f"Request: {self.request!r}")
