"""
Ingest Agent — parses the raw error/stack trace into structured fields.

This is the foundation of the pipeline: every downstream agent (which commits
to check, which file to read, which past incidents to search) keys off what
this node extracts.
"""
from agents.llm import chat_json
from agents.logging import log_agent_step, timed
from agents.state import PipelineState

AGENT_NAME = "ingest"

SYSTEM_PROMPT = """You parse production error reports into structured data.

Given a raw error message or stack trace, extract the failure point. Respond with
a JSON object containing exactly these keys:

  "service"         - the owning service/app name if identifiable, else null
  "error_type"      - the exception class, e.g. "AttributeError", "OperationalError"
  "error_message"   - the human-readable message, without the type prefix
  "file"            - path of the file where the failure originated
  "function"        - the function/method name at the failure point
  "line"            - integer line number, or null
  "error_signature" - a short normalized signature for matching similar incidents.
                      Strip variable data (ids, values, timestamps, memory addresses).
                      Example: "AttributeError: NoneType has no attribute 'items' in orders.checkout.calculate_total"

Rules:
- For a multi-frame traceback, use the DEEPEST frame in application code (the last
  one listed), not framework/library frames, as the failure point.
- Use null for anything you genuinely cannot determine. Never invent a file or line.
"""


def ingest_node(state: PipelineState) -> dict:
    incident_id = state["incident_id"]
    submitted_service = state.get("service", "")
    node_input = {
        "raw_error": state.get("raw_error", ""),
        "service": submitted_service,
    }

    with timed() as elapsed:
        user_prompt = f"Raw error report:\n\n{state.get('raw_error', '')}"
        if submitted_service:
            user_prompt += f"\n\nThe submitter labelled this service: {submitted_service}"

        parsed = chat_json(SYSTEM_PROMPT, user_prompt)

        # Trust the human-supplied service over the model's guess.
        service = submitted_service or parsed.get("service") or "unknown"

        result = {
            "service": service,
            "error_type": parsed.get("error_type"),
            "error_message": parsed.get("error_message"),
            "file": parsed.get("file"),
            "function": parsed.get("function"),
            "line": parsed.get("line"),
            "error_signature": parsed.get("error_signature"),
        }

    log_agent_step(
        incident_id=incident_id,
        agent_name=AGENT_NAME,
        input=node_input,
        output=result,
        duration_ms=elapsed(),
    )
    return {"parsed": result}
