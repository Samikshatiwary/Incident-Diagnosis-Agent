"""
Real-time pipeline events over Redis pub/sub.

The diagnosis pipeline runs in the Celery worker, while the browser is connected
to the web process. They are different processes, so per-agent progress is relayed
through Redis (already our Celery broker) and streamed to the browser as SSE.

Publishing is BEST-EFFORT: a failed publish must never break diagnosis, so every
publish is wrapped and swallowed. The reasoning trail in Postgres remains the
source of truth; these events are just a live view of it.
"""
import json
import logging

import redis
from django.conf import settings

logger = logging.getLogger(__name__)

_client: redis.Redis | None = None


def client() -> redis.Redis:
    """Shared Redis client (text mode) for pub/sub."""
    global _client
    if _client is None:
        _client = redis.Redis.from_url(settings.CELERY_BROKER_URL, decode_responses=True)
    return _client


def channel(incident_id: int) -> str:
    return f"incident:{incident_id}:events"


def publish(incident_id: int, event_type: str, **payload) -> None:
    """Publish one event. Never raises — streaming is an enhancement, not a dependency."""
    try:
        message = json.dumps({"type": event_type, **payload})
        client().publish(channel(incident_id), message)
    except Exception as exc:  # noqa: BLE001 - best-effort by design
        logger.debug("event publish failed (non-fatal): %s", exc)
