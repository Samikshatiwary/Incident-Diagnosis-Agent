"""
Shared state passed between LangGraph nodes.

Each node reads what it needs from PipelineState and returns a partial dict
that LangGraph merges back in. Nodes never talk to each other directly.
"""
from typing import Any, TypedDict


class PipelineState(TypedDict, total=False):
    # --- seeded by the Celery task before the graph runs ---
    incident_id: int
    raw_error: str
    service: str

    # --- produced by each node (one field per node) ---
    parsed: dict[str, Any]              # Ingest Agent
    deploys: dict[str, Any]             # Deploy Correlator Agent
    code_context: dict[str, Any]        # Code Context Agent
    similar_incidents: dict[str, Any]   # Historical Incident Agent
    diagnosis: dict[str, Any]           # Diagnosis Agent
    report: dict[str, Any]              # Reporter Agent


# Pipeline order. Used to stamp AgentStep.sequence so the reasoning trail
# renders in the right order in the dashboard.
PIPELINE_ORDER: list[str] = [
    "ingest",
    "deploy_correlator",
    "code_context",
    "historical_incident",
    "diagnosis",
    "reporter",
]

AGENT_SEQUENCE: dict[str, int] = {name: i + 1 for i, name in enumerate(PIPELINE_ORDER)}
