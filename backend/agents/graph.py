"""
The LangGraph pipeline.

Ingest -> Deploy Correlator -> Code Context -> Historical Incident -> Diagnosis -> Reporter

Each node reads PipelineState, does its work, logs an AgentStep, and returns a
partial state dict that LangGraph merges in.
"""
import time
from functools import lru_cache

from langgraph.graph import END, StateGraph

from agents import events
from agents.nodes.code_context import code_context_node
from agents.nodes.deploy_correlator import deploy_correlator_node
from agents.nodes.diagnosis import diagnosis_node
from agents.nodes.historical_incident import historical_incident_node
from agents.nodes.ingest import ingest_node
from agents.nodes.reporter import reporter_node
from agents.state import AGENT_SEQUENCE, PIPELINE_ORDER, PipelineState

NODES = {
    "ingest": ingest_node,
    "deploy_correlator": deploy_correlator_node,
    "code_context": code_context_node,
    "historical_incident": historical_incident_node,
    "diagnosis": diagnosis_node,
    "reporter": reporter_node,
}


def _node_id(agent_name: str) -> str:
    """
    Graph node id for an agent.

    LangGraph rejects a node whose name collides with a state key (e.g. the
    'diagnosis' agent vs. the 'diagnosis' state field), so graph ids carry an
    '_agent' suffix. Display names in the reasoning trail come from each node's
    AGENT_NAME constant and are unaffected.
    """
    return f"{agent_name}_agent"


def _instrumented(name: str, fn):
    """Wrap a node so it emits agent_started / agent_completed events for live streaming."""

    def wrapped(state: PipelineState) -> dict:
        incident_id = state["incident_id"]
        sequence = AGENT_SEQUENCE.get(name, 0)
        events.publish(incident_id, "agent_started", agent=name, sequence=sequence)
        start = time.perf_counter()
        result = fn(state)
        duration_ms = int((time.perf_counter() - start) * 1000)
        events.publish(
            incident_id, "agent_completed", agent=name, sequence=sequence, duration_ms=duration_ms
        )
        return result

    return wrapped


@lru_cache(maxsize=1)
def build_graph():
    """Build and compile the pipeline. Cached — the graph is stateless."""
    builder = StateGraph(PipelineState)

    for name in PIPELINE_ORDER:
        builder.add_node(_node_id(name), _instrumented(name, NODES[name]))

    builder.set_entry_point(_node_id(PIPELINE_ORDER[0]))
    # Chain each node to the next, then finish.
    for current, following in zip(PIPELINE_ORDER, PIPELINE_ORDER[1:]):
        builder.add_edge(_node_id(current), _node_id(following))
    builder.add_edge(_node_id(PIPELINE_ORDER[-1]), END)

    return builder.compile()
