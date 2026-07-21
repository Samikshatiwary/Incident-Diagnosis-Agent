"""
Deploy Correlator Agent — finds the commits that could plausibly have introduced
the failure.

Deliberately deterministic: it gathers git facts and does NOT decide which commit
is guilty. Judgment belongs to the Diagnosis agent, which weighs this evidence
against the code and past incidents. Keeping retrieval and judgment separate is
what makes the reasoning trail auditable.
"""
from agents import gitrepo
from agents.logging import log_agent_step, timed
from agents.state import PipelineState

AGENT_NAME = "deploy_correlator"

MAX_FILE_COMMITS = 8
MAX_RECENT_COMMITS = 6


def deploy_correlator_node(state: PipelineState) -> dict:
    incident_id = state["incident_id"]
    parsed = state.get("parsed", {}) or {}
    trace_file = parsed.get("file")
    node_input = {"service": parsed.get("service"), "file": trace_file}

    with timed() as elapsed:
        try:
            repo = str(gitrepo.repo_path())
            resolved = gitrepo.resolve_path(trace_file)

            candidates = []
            if resolved:
                for commit in gitrepo.commits_touching(resolved, MAX_FILE_COMMITS):
                    candidates.append({**commit, "touched_failing_file": True})

            # Recent history everywhere, so a fault introduced in a *different*
            # file (config, shared helper) is still visible to the Diagnosis agent.
            seen = {c["sha"] for c in candidates}
            for commit in gitrepo.recent_commits(MAX_RECENT_COMMITS):
                if commit["sha"] not in seen:
                    candidates.append(
                        {
                            **commit,
                            "touched_failing_file": False,
                            "files_changed": gitrepo.files_changed(commit["sha"]),
                        }
                    )

            result = {
                "searched_repo": repo,
                "resolved_file": resolved,
                "resolved": resolved is not None,
                "candidate_commits": candidates,
            }
            if not resolved:
                result["note"] = (
                    f"Could not map trace path {trace_file!r} to a file in the repo; "
                    "showing recent repo-wide history only."
                )
        except gitrepo.RepoUnavailable as exc:
            # Degrade honestly: an unavailable repo is missing evidence, not a
            # pipeline failure. Diagnosis will lower its confidence accordingly.
            result = {
                "searched_repo": None,
                "resolved": False,
                "candidate_commits": [],
                "error": str(exc),
            }

    log_agent_step(
        incident_id=incident_id,
        agent_name=AGENT_NAME,
        input=node_input,
        output=result,
        duration_ms=elapsed(),
    )
    return {"deploys": result}
