"""
Historical Incident Agent — searches the vector store for past resolved incidents
with a similar error signature, and surfaces what fixed them.

Like the other retrieval agents it draws no conclusions: prior fixes are evidence
for the Diagnosis agent to weigh, not answers. A similar-looking past incident is
frequently a different bug, so matches are returned with their distance rather
than presented as conclusions.
"""
from agents import vectorstore
from agents.logging import log_agent_step, timed
from agents.state import PipelineState

AGENT_NAME = "historical_incident"

MAX_MATCHES = 3


def historical_incident_node(state: PipelineState) -> dict:
    incident_id = state["incident_id"]
    parsed = state.get("parsed", {}) or {}

    # The Ingest agent builds a normalized signature for exactly this purpose;
    # fall back to the raw error when it is unavailable.
    query = parsed.get("error_signature") or state.get("raw_error", "")[:500]
    node_input = {
        "query": query,
        "error_type": parsed.get("error_type"),
    }

    with timed() as elapsed:
        try:
            matches = vectorstore.search(query, n_results=MAX_MATCHES)
            result = {
                "matches": matches,
                "match_count": len(matches),
            }
            if not matches:
                result["note"] = "Knowledge base is empty; no prior incidents to compare against."
        except vectorstore.VectorStoreUnavailable as exc:
            # Missing evidence, not a pipeline failure — Diagnosis lowers confidence.
            result = {"matches": [], "match_count": 0, "error": str(exc)}

    log_agent_step(
        incident_id=incident_id,
        agent_name=AGENT_NAME,
        input=node_input,
        output=result,
        duration_ms=elapsed(),
    )
    return {"similar_incidents": result}
