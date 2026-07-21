"""
Read-only git access to the target application repository.

The Deploy Correlator and Code Context agents both need to query the same repo,
so the subprocess handling, path resolution and truncation rules live here once.

Everything is read-only: this system diagnoses, it never modifies the target repo.
"""
import subprocess
from functools import lru_cache
from pathlib import Path

from django.conf import settings

RECORD_SEP = "\x1f"


class RepoUnavailable(RuntimeError):
    """The configured repo is missing or is not a git repository."""


def repo_path() -> Path:
    configured = settings.SAMPLE_APP_REPO_PATH
    if not configured:
        raise RepoUnavailable("SAMPLE_APP_REPO_PATH is not set.")
    path = Path(configured)
    if not (path / ".git").exists():
        raise RepoUnavailable(
            f"{path} is not a git repository. Build it with: python sample_buggy_app/build_repo.py"
        )
    return path


def _git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=repo_path(),
        capture_output=True,
        text=True,
        timeout=20,
    )
    if result.returncode != 0:
        raise RepoUnavailable(f"git {' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout


@lru_cache(maxsize=1)
def tracked_files() -> tuple[str, ...]:
    return tuple(line for line in _git("ls-files").splitlines() if line)


def resolve_path(trace_path: str | None) -> str | None:
    """
    Map a path from a stack trace onto a file in the repo.

    Traces carry deployment paths like '/app/orders/checkout.py' while the repo
    knows it as 'orders/checkout.py', so match on the longest common suffix.
    """
    if not trace_path:
        return None

    normalized = trace_path.replace("\\", "/").lstrip("/")
    files = tracked_files()

    if normalized in files:
        return normalized

    # Walk suffixes: orders/checkout.py, then checkout.py.
    parts = normalized.split("/")
    for start in range(len(parts)):
        candidate = "/".join(parts[start:])
        matches = [f for f in files if f == candidate or f.endswith("/" + candidate)]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            # Ambiguous basename (e.g. two views.py) - prefer the longest match.
            return max(matches, key=len)
    return None


def _parse_log(raw: str) -> list[dict]:
    commits = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        sha, author, date, subject = line.split(RECORD_SEP)
        commits.append(
            {
                "sha": sha,
                "short_sha": sha[:10],
                "author": author,
                "date": date,
                "message": subject,
            }
        )
    return commits


_LOG_FORMAT = f"--format=%H{RECORD_SEP}%an{RECORD_SEP}%aI{RECORD_SEP}%s"


def commits_touching(path: str, limit: int = 10) -> list[dict]:
    """Commits that modified `path`, newest first."""
    raw = _git("log", f"-{limit}", _LOG_FORMAT, "--follow", "--", path)
    return _parse_log(raw)


def recent_commits(limit: int = 10) -> list[dict]:
    """Most recent commits anywhere in the repo, newest first."""
    return _parse_log(_git("log", f"-{limit}", _LOG_FORMAT))


def files_changed(sha: str) -> list[str]:
    raw = _git("show", "--name-only", "--format=", sha)
    return [line for line in raw.splitlines() if line.strip()]


def file_patch(sha: str, path: str, max_chars: int = 2000) -> str:
    """The diff a single commit made to a single file, truncated for prompting."""
    raw = _git("show", "--format=", "--unified=3", sha, "--", path)
    if len(raw) > max_chars:
        return raw[:max_chars] + "\n... [truncated]"
    return raw.strip()


def read_source(path: str, line: int | None = None, context: int = 25) -> dict:
    """
    Current contents of `path`, narrowed to a window around `line` when known.

    Returns the snippet plus the line range it covers, so the model can cite
    real line numbers rather than guessing.
    """
    text = (repo_path() / path).read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()

    if line is None:
        start, end = 1, min(len(lines), context * 2)
    else:
        start = max(1, line - context)
        end = min(len(lines), line + context)

    numbered = "\n".join(f"{n:>4} | {lines[n - 1]}" for n in range(start, end + 1))
    return {
        "path": path,
        "start_line": start,
        "end_line": end,
        "total_lines": len(lines),
        "snippet": numbered,
    }
