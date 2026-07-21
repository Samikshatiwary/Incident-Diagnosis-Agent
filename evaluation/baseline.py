"""
The naive baseline the agent must beat.

This is what a developer does without any AI: read the stack trace, find the
file that failed, and look at the last few commits that touched it.

It deliberately uses a plain regex — not the LLM — to find the failing file.
Giving the baseline an AI parser would make it a different system and the
comparison meaningless.
"""
import re

from agents import gitrepo

# Matches CPython traceback frames:  File "/app/orders/checkout.py", line 12, in calculate_total
FRAME_RE = re.compile(r'File "(?P<path>[^"]+)", line (?P<line>\d+)')

DEFAULT_LIMIT = 5


def extract_failing_frame(stacktrace: str) -> tuple[str | None, int | None]:
    """Return (path, line) of the deepest frame — the last one listed."""
    frames = list(FRAME_RE.finditer(stacktrace))
    if not frames:
        return None, None
    deepest = frames[-1]
    return deepest.group("path"), int(deepest.group("line"))


def baseline_commits(stacktrace: str, limit: int = DEFAULT_LIMIT) -> list[dict]:
    """The `limit` most recent commits touching the failing file, newest first."""
    path, _ = extract_failing_frame(stacktrace)
    if not path:
        return []
    try:
        resolved = gitrepo.resolve_path(path)
        if not resolved:
            return []
        return gitrepo.commits_touching(resolved, limit)
    except gitrepo.RepoUnavailable:
        return []
