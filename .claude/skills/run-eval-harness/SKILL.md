---
name: run-eval-harness
description: Run the injected-bug evaluation suite against the agent pipeline and report accuracy vs. the naive baseline. Use whenever the user wants to evaluate, score, benchmark, or measure the agent's diagnosis accuracy, or compare it to the baseline. This is the project's key differentiator, so results must be reproducible and honestly reported.
---

# Run the evaluation harness

The eval harness feeds each injected bug's stack trace through the full agent pipeline and checks whether the agent identified the responsible change. It also runs a **naive baseline** ("show the last 5 commits touching the file at the failure point") so the agent's value is measured, not asserted.

## What it measures (per case)
- **Responsible-commit hit** — did the top-ranked hypothesis point at the ground-truth commit? (Also track top-3 hit.)
- **Responsible-file hit** — did it name the right file/service?
- **Root-cause match** — do the expected keywords appear in the diagnosis?
- **Confidence calibration** — what confidence did it assign to the correct hypothesis? (High confidence on wrong answers is worse than low confidence.)
- **Baseline comparison** — did the naive baseline's top-5 contain the responsible commit?

## Steps

1. **Preconditions.** Docker services up (Django, Postgres, Redis, Celery worker, Chroma), the historical vector store seeded (`seed-vector-store` skill), and `evaluation/cases.json` populated (`inject-bug` skill).
2. **Run the suite:**
   ```bash
   python evaluation/run_eval.py --all
   # or a single case:
   python evaluation/run_eval.py --case <bug-id>
   ```
   The runner submits each `stacktrace.txt` through the real API/pipeline (not a mock), waits for the diagnosis, and scores it against `expected.json`.
3. **Read the report.** It writes `evaluation/results/latest.json` and prints a table: per-case hit/miss, confidence on correct hypothesis, and an aggregate — agent top-1 accuracy, top-3 accuracy, mean confidence-on-correct, vs. baseline top-5 accuracy.
4. **If accuracy is low, tune — honestly.** Adjust the Diagnosis Agent's ranking/confidence logic, then re-run. Do NOT overfit the fixtures (e.g. hardcoding keywords). If you change scoring, say so.
5. **Report results faithfully.** Include misses and low-confidence-correct cases in any summary/README. A harness that only shows happy paths defeats the purpose.

## Interpreting results
- Agent should beat baseline on **top-1** accuracy and on precision (baseline dumps 5 commits; the agent should name one with reasoning).
- Watch for **overconfidence**: a wrong top-1 at 0.9 confidence is a red flag worth calling out.
- Keep prior `results/` snapshots so you can show improvement over iterations in the README.

## Checklist
- [ ] Ran against the real pipeline, not a mock.
- [ ] Baseline ran on the same cases.
- [ ] Aggregate metrics computed (top-1, top-3, confidence-on-correct, vs baseline).
- [ ] Misses reported, not hidden.
- [ ] No overfitting to fixtures; any scoring change disclosed.
