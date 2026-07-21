---
name: add-agent-node
description: Add a new LangGraph agent node to the Incident Diagnosis Agent pipeline. Use whenever the user wants to add, replace, or scaffold one of the pipeline agents (Ingest, Deploy Correlator, Code Context, Historical Incident, Diagnosis, Reporter) or a brand-new node. Enforces the project's node contract: shared state schema, structured I/O, and MANDATORY AgentStep reasoning-trail logging.
---

# Add a LangGraph agent node

This project's pipeline is a LangGraph `StateGraph` running inside a Celery worker. Every node MUST follow the same contract so the reasoning trail (`AgentStep`) is never lost — that trail is a first-class feature of this product, not optional.

## The node contract

Every agent node is a function `def <name>_node(state: PipelineState) -> dict`:

1. **Reads** from the shared `PipelineState` (a `TypedDict`) — never from globals.
2. **Does its work** (LLM call, git query, RAG lookup, etc.).
3. **Logs an `AgentStep`** row to Postgres BEFORE returning: `agent_name`, `input` (what it consumed), `output` (structured result), and a timestamp, all tied to `incident_id`.
4. **Returns** a partial state dict that LangGraph merges into `PipelineState`.

If a node cannot log its `AgentStep`, that is a bug — the whole point is explainability.

## Steps to add a node

1. **Extend the state.** Open `backend/agents/state.py` and add the field(s) this node produces to the `PipelineState` TypedDict. Keep names snake_case and typed.
2. **Create the node file** at `backend/agents/nodes/<name>.py`. Use the template below.
3. **Register it** in `backend/agents/graph.py`: `builder.add_node("<name>", <name>_node)` and wire the edge in pipeline order (Ingest → Deploy Correlator → Code Context → Historical Incident → Diagnosis → Reporter).
4. **LLM calls go through the shared client** in `backend/agents/llm.py` (OpenAI / GPT-4) — never instantiate a client inline, so the provider stays swappable and calls are logged.
5. **Add or update a test** under `backend/agents/tests/` with at least one hand-crafted input asserting the node's output shape and that an `AgentStep` was written.

## Node template

```python
# backend/agents/nodes/<name>.py
from agents.state import PipelineState
from agents.logging import log_agent_step   # writes an AgentStep row
from agents.llm import chat                  # shared OpenAI client wrapper


def <name>_node(state: PipelineState) -> dict:
    incident_id = state["incident_id"]
    node_input = {...}  # exactly what this node consumes from state

    # --- work: LLM call / git query / RAG lookup ---
    result = {...}      # structured output (JSON-serializable)

    log_agent_step(
        incident_id=incident_id,
        agent_name="<name>",
        input=node_input,
        output=result,
    )
    return {"<state_field>": result}
```

## Checklist before you finish
- [ ] `PipelineState` extended with the new output field(s).
- [ ] Node logs an `AgentStep` with real `input` and `output` (not empty).
- [ ] LLM access goes through `agents/llm.py`, not a raw client.
- [ ] Node registered and edged in `graph.py` in the correct pipeline position.
- [ ] A test exists asserting output shape + that an `AgentStep` row was created.
- [ ] Output is JSON-serializable (it gets stored in Postgres).
