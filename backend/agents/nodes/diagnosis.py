"""
Diagnosis Agent — synthesizes evidence from all prior agents into a RANKED list
of root-cause hypotheses, each with a confidence score and supporting evidence.

This is the judgment core of the product. Confidence calibration matters as much
as the ranking: a confidently wrong answer is worse than an honestly uncertain
one, so the prompt forces confidence DOWN when evidence is missing.
"""
import json

from agents.llm import chat_json
from agents.logging import log_agent_step, timed
from agents.state import PipelineState

AGENT_NAME = "diagnosis"

SYSTEM_PROMPT = """You are a senior SRE diagnosing a production incident.

You receive evidence gathered by other agents:
  parsed            - structured facts from the stack trace
  deploys           - recent commits that may have introduced the fault
  code_context      - source at the failure point and recent diffs
  similar_incidents - past resolved incidents with matching error signatures

Produce a RANKED list of root-cause hypotheses. Respond with a JSON object:

{
  "ranked_hypotheses": [
    {
      "root_cause": "One specific, concrete sentence naming what actually went wrong.",
      "confidence": 0.0,
      "evidence": ["short factual statements drawn ONLY from the evidence above"],
      "responsible_commit": "commit sha if the evidence names one, else null"
    }
  ],
  "suggested_fix": "Concrete change a developer should make. Describe it; do not output a patch."
}

Rules for ranking:
- Order hypotheses most-likely first. Give 2-4 of them. A single hypothesis is
  acceptable only when the evidence is genuinely conclusive.
- Hypotheses must be DISTINCT explanations, not restatements of each other.

Rules for confidence (calibration is critical - be conservative):
- confidence is a probability from 0.0 to 1.0 that this hypothesis is the true root cause.
- Above 0.8 requires direct evidence: a specific commit or diff that plainly causes this error.
- 0.4-0.7 when the stack trace strongly implies the mechanism but nothing confirms
  WHICH change introduced it.
- Below 0.4 when you are largely inferring from the error type alone.
- If deploys, code_context and similar_incidents are all empty or marked "stub",
  you have NO evidence about the responsible change. Cap every confidence at 0.5
  and say so plainly in the evidence list.
- Confidences do not need to sum to 1.0.

Hard rules:
- NEVER invent a commit sha, file, or line that is not present in the evidence.
- Do not suggest auto-applying anything. This system advises; humans decide.
"""


def diagnosis_node(state: PipelineState) -> dict:
    incident_id = state["incident_id"]
    node_input = {
        "parsed": state.get("parsed", {}),
        "deploys": state.get("deploys", {}),
        "code_context": state.get("code_context", {}),
        "similar_incidents": state.get("similar_incidents", {}),
    }

    with timed() as elapsed:
        user_prompt = (
            "Raw error:\n"
            f"{state.get('raw_error', '')}\n\n"
            "Evidence collected by the pipeline:\n"
            f"{json.dumps(node_input, indent=2, default=str)}"
        )
        response = chat_json(SYSTEM_PROMPT, user_prompt)

        hypotheses = []
        for item in response.get("ranked_hypotheses", []) or []:
            if not isinstance(item, dict):
                continue
            try:
                confidence = float(item.get("confidence", 0.0))
            except (TypeError, ValueError):
                confidence = 0.0
            hypotheses.append(
                {
                    "root_cause": item.get("root_cause", ""),
                    # Clamp so a stray value can't render as 4200% in the UI.
                    "confidence": max(0.0, min(1.0, confidence)),
                    "evidence": item.get("evidence", []) or [],
                    "responsible_commit": item.get("responsible_commit"),
                }
            )

        # Trust the model's ordering, but guarantee the top item is the most confident.
        hypotheses.sort(key=lambda h: h["confidence"], reverse=True)

        result = {
            "ranked_hypotheses": hypotheses,
            "suggested_fix": response.get("suggested_fix", "") or "",
        }

    log_agent_step(
        incident_id=incident_id,
        agent_name=AGENT_NAME,
        input=node_input,
        output=result,
        duration_ms=elapsed(),
    )
    return {"diagnosis": result}
