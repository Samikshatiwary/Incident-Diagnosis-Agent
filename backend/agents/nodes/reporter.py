"""
Reporter Agent — turns the structured diagnosis into a clear incident report a
human on-call engineer can read in 30 seconds.

Falls back to a deterministic template if the model call fails: a missing
narrative should never lose the diagnosis we already computed.
"""
import json

from agents.llm import chat
from agents.logging import log_agent_step, timed
from agents.state import PipelineState

AGENT_NAME = "reporter"

SYSTEM_PROMPT = """You write incident reports for on-call engineers.

Given a structured diagnosis, write a concise Markdown report with exactly these
sections:

## What broke
One or two sentences in plain language.

## Why (most likely)
The top hypothesis and the reasoning behind it. Mention its confidence as a
percentage and, if confidence is below 60%, say explicitly what evidence is
missing to be sure.

## Other possibilities
Brief bullets for the remaining hypotheses. Omit this section if there are none.

## Suggested fix
What a developer should change. Advisory only.

Rules:
- Use ONLY facts present in the diagnosis. Never invent commits, files or line numbers.
- Be direct and specific. No filler, no apologies, no restating the instructions.
- Keep the whole report under 250 words.
"""


def _fallback_report(diagnosis: dict) -> str:
    """Deterministic report used if the model call fails."""
    hypotheses = diagnosis.get("ranked_hypotheses", []) or []
    lines = ["# Incident report", ""]
    if hypotheses:
        lines.append("## Ranked root-cause hypotheses")
        for i, h in enumerate(hypotheses, start=1):
            lines.append(
                f"{i}. **{h.get('root_cause', 'unknown')}** — confidence {h.get('confidence', 0.0):.0%}"
            )
    else:
        lines.append("_No hypotheses produced._")

    fix = diagnosis.get("suggested_fix")
    if fix:
        lines += ["", "## Suggested fix", fix]
    return "\n".join(lines)


def reporter_node(state: PipelineState) -> dict:
    incident_id = state["incident_id"]
    diagnosis = state.get("diagnosis", {}) or {}
    node_input = {"diagnosis": diagnosis}

    with timed() as elapsed:
        try:
            report_markdown = chat(
                SYSTEM_PROMPT,
                "Structured diagnosis:\n"
                f"{json.dumps(diagnosis, indent=2, default=str)}\n\n"
                f"Original error:\n{state.get('raw_error', '')}",
            ).strip()
            used_fallback = False
        except Exception as exc:  # noqa: BLE001 - never lose the diagnosis over formatting
            report_markdown = _fallback_report(diagnosis)
            used_fallback = True
            report_markdown += f"\n\n_(Narrative generation failed: {type(exc).__name__})_"

        if not report_markdown:
            report_markdown = _fallback_report(diagnosis)
            used_fallback = True

        result = {"report_markdown": report_markdown, "used_fallback": used_fallback}

    log_agent_step(
        incident_id=incident_id,
        agent_name=AGENT_NAME,
        input=node_input,
        output=result,
        duration_ms=elapsed(),
    )
    return {"report": result}
