"""
Reasoning-trail logging.

Every agent node MUST call log_agent_step() before returning. This is what
makes the system explainable — we store each agent's input and output, not
just the final answer.
"""
import time
from contextlib import contextmanager
from typing import Any

from agents.state import AGENT_SEQUENCE
from incidents.models import AgentStep


def log_agent_step(
    *,
    incident_id: int,
    agent_name: str,
    input: dict[str, Any],
    output: dict[str, Any],
    duration_ms: int | None = None,
) -> AgentStep:
    """Persist one agent's input/output to Postgres as an AgentStep row."""
    return AgentStep.objects.create(
        incident_id=incident_id,
        agent_name=agent_name,
        input=input,
        output=output,
        sequence=AGENT_SEQUENCE.get(agent_name, 0),
        duration_ms=duration_ms,
    )


@contextmanager
def timed():
    """
    Measure a node's work in milliseconds.

        with timed() as t:
            result = do_work()
        log_agent_step(..., duration_ms=t())
    """
    start = time.perf_counter()
    elapsed: dict[str, int] = {}
    yield lambda: elapsed.get("ms", int((time.perf_counter() - start) * 1000))
    elapsed["ms"] = int((time.perf_counter() - start) * 1000)
