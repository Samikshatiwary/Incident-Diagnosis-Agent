"""
Regenerate the sample buggy app as a real git repository, and emit the
evaluation fixtures that record ground truth.

Usage (from the project root):

    python sample_buggy_app/build_repo.py

Output:
    sample_buggy_app/repo/                 - a git repo with real history
    evaluation/fixtures/<bug-id>/          - stacktrace.txt + expected.json
    evaluation/cases.json                  - the list of registered bug ids

The whole repo is rebuilt from scratch every run, so the evaluation is
reproducible: same spec in, same history out (only SHAs differ).
"""
import json
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app_spec import BASELINE_FILES, COMMITS  # noqa: E402

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parent
REPO_DIR = HERE / "repo"
FIXTURES_DIR = PROJECT_ROOT / "evaluation" / "fixtures"
CASES_FILE = PROJECT_ROOT / "evaluation" / "cases.json"

AUTHORS = [
    ("Priya Raman", "priya@shopfast.example"),
    ("Sam Okafor", "sam@shopfast.example"),
    ("Lena Fischer", "lena@shopfast.example"),
]

# Commits are dated backwards from "now" so recency looks realistic.
START = datetime.now(timezone.utc) - timedelta(days=30)


def run_git(*args: str, env_extra: dict | None = None) -> str:
    env = None
    if env_extra:
        import os

        env = {**os.environ, **env_extra}
    result = subprocess.run(
        ["git", *args],
        cwd=REPO_DIR,
        capture_output=True,
        text=True,
        check=True,
        env=env,
    )
    return result.stdout.strip()


def write_file(relative_path: str, content: str) -> None:
    path = REPO_DIR / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def apply_edits(edits: dict[str, tuple[str, str]], message: str) -> None:
    """Apply (find, replace) edits, failing loudly if a pattern doesn't match once."""
    for relative_path, (find, replace) in edits.items():
        path = REPO_DIR / relative_path
        current = path.read_text(encoding="utf-8")
        occurrences = current.count(find)
        if occurrences != 1:
            raise SystemExit(
                f"Commit {message!r}: pattern for {relative_path} matched "
                f"{occurrences} times (expected exactly 1).\nPattern:\n{find}"
            )
        path.write_text(current.replace(find, replace), encoding="utf-8")


def commit(message: str, index: int) -> str:
    """Stage everything and commit with a deterministic-ish author and date."""
    name, email = AUTHORS[index % len(AUTHORS)]
    when = (START + timedelta(days=index * 2, hours=index)).isoformat()
    run_git("add", "-A")
    run_git(
        "-c",
        f"user.name={name}",
        "-c",
        f"user.email={email}",
        "commit",
        "-m",
        message,
        "--date",
        when,
        env_extra={"GIT_COMMITTER_DATE": when},
    )
    return run_git("rev-parse", "HEAD")


def build() -> None:
    if REPO_DIR.exists():
        shutil.rmtree(REPO_DIR)
    REPO_DIR.mkdir(parents=True)

    run_git("init", "-q", "-b", "main")

    # --- baseline commit ---
    for relative_path, content in BASELINE_FILES.items():
        write_file(relative_path, content)
    commit("initial commit: shopfast services", 0)

    # --- history: decoys and bugs, in spec order ---
    bugs: list[dict] = []
    for position, spec in enumerate(COMMITS, start=1):
        apply_edits(spec["edits"], spec["message"])
        sha = commit(spec["message"], position)
        if spec["kind"] == "bug":
            bugs.append({**spec, "sha": sha})

    # --- fixtures ---
    if FIXTURES_DIR.exists():
        shutil.rmtree(FIXTURES_DIR)
    FIXTURES_DIR.mkdir(parents=True)

    case_ids = []
    for bug in bugs:
        case_dir = FIXTURES_DIR / bug["id"]
        case_dir.mkdir(parents=True)
        (case_dir / "stacktrace.txt").write_text(bug["stacktrace"], encoding="utf-8")

        changed_file = next(iter(bug["edits"]))
        expected = {
            "bug_id": bug["id"],
            "bug_class": bug["bug_class"],
            "service": bug["service"],
            "responsible_commit": bug["sha"],
            "responsible_file": changed_file,
            "expected_root_cause_keywords": bug["expected_keywords"],
            "expected_fix_summary": bug["expected_fix"],
        }
        (case_dir / "expected.json").write_text(
            json.dumps(expected, indent=2) + "\n", encoding="utf-8"
        )
        case_ids.append(bug["id"])

    CASES_FILE.parent.mkdir(parents=True, exist_ok=True)
    CASES_FILE.write_text(json.dumps({"cases": case_ids}, indent=2) + "\n", encoding="utf-8")

    total_commits = int(run_git("rev-list", "--count", "HEAD"))
    print(f"Repo:      {REPO_DIR}")
    print(f"Commits:   {total_commits} ({len(bugs)} inject bugs, rest are decoys)")
    print(f"Fixtures:  {FIXTURES_DIR} ({len(case_ids)} cases)")
    print()
    for bug in bugs:
        print(f"  {bug['sha'][:10]}  {bug['id']:<28} {bug['message']}")


if __name__ == "__main__":
    build()
