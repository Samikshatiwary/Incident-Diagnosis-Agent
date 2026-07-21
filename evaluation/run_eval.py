"""
Run the injected-bug evaluation suite and report accuracy vs. the naive baseline.

Usage (inside the web container, from the project root on the host):

    docker compose exec web python /evaluation/run_eval.py --all
    docker compose exec web python /evaluation/run_eval.py --case null-deref-cart

Scope note (stated plainly so results aren't oversold):
Each case runs the REAL pipeline — real LangGraph graph, real LLM calls, real
git queries — by invoking the Celery task function directly rather than going
over HTTP + Redis. The transport layer is exercised separately by the app itself;
excluding it here keeps the measurement about diagnosis quality, not queueing.
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

# The script lives at /evaluation but Django lives at /app.
sys.path.insert(0, "/app")
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "incident_agent.settings")

import django  # noqa: E402

django.setup()

from baseline import DEFAULT_LIMIT, baseline_commits  # noqa: E402
from agents.tasks import run_diagnosis_pipeline  # noqa: E402
from incidents.models import Incident  # noqa: E402

EVAL_DIR = Path(__file__).resolve().parent
FIXTURES_DIR = EVAL_DIR / "fixtures"
RESULTS_DIR = EVAL_DIR / "results"
CASES_FILE = EVAL_DIR / "cases.json"

TOP_N = 3
OVERCONFIDENT_THRESHOLD = 0.8
PAUSE_BETWEEN_CASES_SECONDS = 3


def same_commit(a: str | None, b: str | None) -> bool:
    """Compare shas that may be full or abbreviated."""
    if not a or not b:
        return False
    a, b = a.strip().lower(), b.strip().lower()
    return a.startswith(b) or b.startswith(a)


def score_case(case_id: str, expected: dict, diagnosis, stacktrace: str) -> dict:
    hypotheses = (diagnosis.ranked_hypotheses if diagnosis else []) or []
    truth_sha = expected["responsible_commit"]

    # --- agent: did it name the right commit? ---
    ranked_shas = [h.get("responsible_commit") for h in hypotheses]
    top1_hit = same_commit(ranked_shas[0] if ranked_shas else None, truth_sha)
    topn_hit = any(same_commit(sha, truth_sha) for sha in ranked_shas[:TOP_N])

    # Confidence attached to the CORRECT hypothesis, wherever it ranked.
    confidence_on_correct = None
    for hypothesis in hypotheses:
        if same_commit(hypothesis.get("responsible_commit"), truth_sha):
            confidence_on_correct = hypothesis.get("confidence")
            break
    top_confidence = hypotheses[0].get("confidence") if hypotheses else None

    # --- did it point at the right file / reason correctly? ---
    blob = json.dumps(
        {
            "hypotheses": hypotheses,
            "fix": diagnosis.suggested_fix if diagnosis else "",
        },
        default=str,
    ).lower()
    file_hit = Path(expected["responsible_file"]).name.lower() in blob
    keywords = [k.lower() for k in expected.get("expected_root_cause_keywords", [])]
    matched = [k for k in keywords if k in blob]

    # --- baseline: is the truth in its top-5 most recent commits? ---
    base = baseline_commits(stacktrace, DEFAULT_LIMIT)
    base_shas = [c["sha"] for c in base]
    baseline_top1 = same_commit(base_shas[0] if base_shas else None, truth_sha)
    baseline_topn = any(same_commit(sha, truth_sha) for sha in base_shas)

    return {
        "case": case_id,
        "bug_class": expected["bug_class"],
        "truth_commit": truth_sha[:10],
        "agent_top1_commit": (ranked_shas[0] or "")[:10] if ranked_shas else "",
        "agent_top1_hit": top1_hit,
        f"agent_top{TOP_N}_hit": topn_hit,
        "file_hit": file_hit,
        "keywords_matched": f"{len(matched)}/{len(keywords)}",
        "keyword_hit": len(matched) >= max(1, len(keywords) // 2),
        "confidence_on_correct": confidence_on_correct,
        "top_confidence": top_confidence,
        "baseline_top1_hit": baseline_top1,
        f"baseline_top{DEFAULT_LIMIT}_hit": baseline_topn,
        "hypothesis_count": len(hypotheses),
    }


def run_case(case_id: str) -> dict:
    case_dir = FIXTURES_DIR / case_id
    stacktrace = (case_dir / "stacktrace.txt").read_text(encoding="utf-8")
    expected = json.loads((case_dir / "expected.json").read_text(encoding="utf-8"))

    incident = Incident.objects.create(raw_error=stacktrace, service="")
    try:
        run_diagnosis_pipeline(incident.id)
    except Exception as exc:  # noqa: BLE001 - a crashed case is a failed case, not a crashed suite
        # The baseline is independent of the agent, so still score it — otherwise
        # an agent crash would silently flatter the comparison.
        truth = expected["responsible_commit"]
        base_shas = [c["sha"] for c in baseline_commits(stacktrace, DEFAULT_LIMIT)]
        return {
            "case": case_id,
            "bug_class": expected["bug_class"],
            "truth_commit": truth[:10],
            "agent_top1_commit": "",
            "error": f"{type(exc).__name__}: {exc}",
            "agent_top1_hit": False,
            f"agent_top{TOP_N}_hit": False,
            "file_hit": False,
            "keywords_matched": "0/0",
            "keyword_hit": False,
            "confidence_on_correct": None,
            "top_confidence": None,
            "baseline_top1_hit": same_commit(base_shas[0] if base_shas else None, truth),
            f"baseline_top{DEFAULT_LIMIT}_hit": any(same_commit(s, truth) for s in base_shas),
            "incident_id": incident.id,
        }

    incident.refresh_from_db()
    diagnosis = getattr(incident, "diagnosis", None)
    row = score_case(case_id, expected, diagnosis, stacktrace)
    row["incident_id"] = incident.id
    return row


def aggregate(rows: list[dict]) -> dict:
    total = len(rows)
    if not total:
        return {}

    def rate(key: str) -> float:
        return sum(1 for r in rows if r.get(key)) / total

    correct = [r for r in rows if r.get("agent_top1_hit")]
    wrong = [r for r in rows if not r.get("agent_top1_hit")]

    def mean_conf(subset, key):
        values = [r.get(key) for r in subset if isinstance(r.get(key), (int, float))]
        return round(sum(values) / len(values), 3) if values else None

    overconfident = [
        r["case"]
        for r in wrong
        if isinstance(r.get("top_confidence"), (int, float))
        and r["top_confidence"] >= OVERCONFIDENT_THRESHOLD
    ]

    return {
        "cases": total,
        "errored_cases": [r["case"] for r in rows if r.get("error")],
        "agent_top1_accuracy": round(rate("agent_top1_hit"), 3),
        f"agent_top{TOP_N}_accuracy": round(rate(f"agent_top{TOP_N}_hit"), 3),
        "file_accuracy": round(rate("file_hit"), 3),
        "keyword_accuracy": round(rate("keyword_hit"), 3),
        "baseline_top1_accuracy": round(rate("baseline_top1_hit"), 3),
        f"baseline_top{DEFAULT_LIMIT}_accuracy": round(rate(f"baseline_top{DEFAULT_LIMIT}_hit"), 3),
        "mean_confidence_when_correct": mean_conf(correct, "top_confidence"),
        "mean_confidence_when_wrong": mean_conf(wrong, "top_confidence"),
        "overconfident_wrong_cases": overconfident,
    }


def print_report(rows: list[dict], summary: dict) -> None:
    def mark(value) -> str:
        return "PASS" if value else "----"

    print()
    print(f"{'case':<28} {'truth':<11} {'agent':<11} {'top1':<5} {'top3':<5} {'file':<5} {'kw':<6} {'conf':<6} {'base1':<6}")
    print("-" * 96)
    for r in rows:
        if r.get("error"):
            print(f"{r['case']:<28} ERROR: {r['error'][:60]}")
            continue
        conf = r.get("top_confidence")
        print(
            f"{r['case']:<28} "
            f"{r['truth_commit']:<11} "
            f"{(r['agent_top1_commit'] or '-'):<11} "
            f"{mark(r['agent_top1_hit']):<5} "
            f"{mark(r[f'agent_top{TOP_N}_hit']):<5} "
            f"{mark(r['file_hit']):<5} "
            f"{r['keywords_matched']:<6} "
            f"{(f'{conf:.2f}' if isinstance(conf, (int, float)) else '-'):<6} "
            f"{mark(r['baseline_top1_hit']):<6}"
        )

    print()
    print("=" * 60)
    print(f"  cases                       {summary['cases']}")
    if summary["errored_cases"]:
        # Errored cases count as misses; say so rather than quietly averaging them in.
        print(f"  ** ERRORED (counted as misses): {', '.join(summary['errored_cases'])}")
    print(f"  AGENT   top-1 accuracy      {summary['agent_top1_accuracy']:.0%}")
    print(f"  AGENT   top-{TOP_N} accuracy      {summary[f'agent_top{TOP_N}_accuracy']:.0%}")
    print(f"  BASELINE top-1 accuracy     {summary['baseline_top1_accuracy']:.0%}")
    print(f"  BASELINE top-{DEFAULT_LIMIT} accuracy     {summary[f'baseline_top{DEFAULT_LIMIT}_accuracy']:.0%}")
    print(f"  right file                  {summary['file_accuracy']:.0%}")
    print(f"  root-cause keywords         {summary['keyword_accuracy']:.0%}")
    print("  --- calibration ---")
    print(f"  mean confidence when RIGHT  {summary['mean_confidence_when_correct']}")
    print(f"  mean confidence when WRONG  {summary['mean_confidence_when_wrong']}")
    if summary["overconfident_wrong_cases"]:
        print(f"  ** OVERCONFIDENT & WRONG (>={OVERCONFIDENT_THRESHOLD}): "
              f"{', '.join(summary['overconfident_wrong_cases'])}")
    else:
        print("  no wrong answer exceeded the overconfidence threshold")
    print("=" * 60)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the injected-bug evaluation suite.")
    parser.add_argument("--all", action="store_true", help="run every registered case")
    parser.add_argument("--case", help="run a single case by bug id")
    args = parser.parse_args()

    registered = json.loads(CASES_FILE.read_text(encoding="utf-8"))["cases"]
    if args.case:
        if args.case not in registered:
            raise SystemExit(f"Unknown case {args.case!r}. Known: {', '.join(registered)}")
        case_ids = [args.case]
    elif args.all:
        case_ids = registered
    else:
        raise SystemExit("Pass --all or --case <bug-id>.")

    rows = []
    for index, case_id in enumerate(case_ids, start=1):
        print(f"[{index}/{len(case_ids)}] {case_id} ...", flush=True)
        rows.append(run_case(case_id))
        if index < len(case_ids):
            time.sleep(PAUSE_BETWEEN_CASES_SECONDS)  # stay under free-tier rate limits

    summary = aggregate(rows)
    print_report(rows, summary)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "summary": summary,
        "cases": rows,
    }
    (RESULTS_DIR / "latest.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"\nWrote {RESULTS_DIR / 'latest.json'}")


if __name__ == "__main__":
    main()
