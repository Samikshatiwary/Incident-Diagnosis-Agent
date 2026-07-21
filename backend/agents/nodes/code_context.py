"""
Code Context Agent — retrieves the actual source at the failure point and the
diffs of the candidate commits, so the Diagnosis agent reasons over real code
rather than the stack trace text alone.

Like the Deploy Correlator, this node only gathers; it draws no conclusions.
"""
from agents import gitrepo
from agents.logging import log_agent_step, timed
from agents.state import PipelineState

AGENT_NAME = "code_context"

MAX_DIFFS = 5
SOURCE_CONTEXT_LINES = 25


def code_context_node(state: PipelineState) -> dict:
    incident_id = state["incident_id"]
    parsed = state.get("parsed", {}) or {}
    deploys = state.get("deploys", {}) or {}
    candidates = deploys.get("candidate_commits", []) or []

    node_input = {
        "file": parsed.get("file"),
        "line": parsed.get("line"),
        "candidate_commit_count": len(candidates),
    }

    with timed() as elapsed:
        try:
            # Prefer the path the Deploy Correlator already resolved.
            resolved = deploys.get("resolved_file") or gitrepo.resolve_path(parsed.get("file"))

            source = None
            if resolved:
                line = parsed.get("line")
                source = gitrepo.read_source(
                    resolved,
                    line=line if isinstance(line, int) else None,
                    context=SOURCE_CONTEXT_LINES,
                )

            # Diff each candidate against the failing file. Commits that never
            # touched it still matter (config changes), so fall back to their
            # own changed files.
            diffs = []
            for commit in candidates[:MAX_DIFFS]:
                sha = commit["sha"]
                target = resolved if commit.get("touched_failing_file") else None
                if target is None:
                    changed = commit.get("files_changed") or gitrepo.files_changed(sha)
                    target = changed[0] if changed else None
                if not target:
                    continue
                diffs.append(
                    {
                        "sha": sha,
                        "short_sha": commit["short_sha"],
                        "message": commit["message"],
                        "path": target,
                        "patch": gitrepo.file_patch(sha, target),
                    }
                )

            result = {
                "resolved_file": resolved,
                "source_snippet": source,
                "recent_diffs": diffs,
            }
            if not resolved:
                result["note"] = "Failure file could not be located in the repo."
        except gitrepo.RepoUnavailable as exc:
            result = {
                "resolved_file": None,
                "source_snippet": None,
                "recent_diffs": [],
                "error": str(exc),
            }

    log_agent_step(
        incident_id=incident_id,
        agent_name=AGENT_NAME,
        input=node_input,
        output=result,
        duration_ms=elapsed(),
    )
    return {"code_context": result}
