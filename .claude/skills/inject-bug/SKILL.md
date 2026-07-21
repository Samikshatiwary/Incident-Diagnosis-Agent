---
name: inject-bug
description: Inject a realistic bug into the sample_buggy_app as a real git commit, plus a matching expected-diagnosis fixture, so the evaluation harness can score the agent against ground truth. Use whenever the user wants to add a test case / injected bug (null pointer, race condition, bad config, broken API contract, off-by-one, etc.) to the eval suite.
---

# Inject an evaluation bug

The evaluation harness measures whether the agent correctly identifies the responsible change. That only works if each injected bug has **ground truth**: the exact commit that introduced it and the diagnosis we expect the agent to produce. This skill keeps every injected bug consistent and machine-scorable.

## What a good injected bug looks like
- **Realistic** — mirrors a real production failure class (null/None deref, race condition, bad config value, broken API contract, off-by-one, resource leak, wrong env var, timezone bug).
- **Localized** — traceable to one commit touching one service/file, so "responsible commit" is unambiguous.
- **Triggerable** — there is a way to run the app and produce the resulting stack trace deterministically.

## Steps

1. **Pick the bug class and target service/file** in `sample_buggy_app/`. Avoid duplicating an existing bug class unless testing a variant.
2. **Make the code change and commit it in isolation.** The bug must be its own commit so the "responsible commit" is exact:
   ```bash
   # inside the generated repo (its own git repo)
   git add <changed_file>
   git commit -m "orders: simplify total calculation"
   ```
   Record the resulting commit SHA — it is ground truth.

   ⚠️ **The commit message MUST look like ordinary work.** Never write "inject",
   "bug", the bug-id, or the bug class in the message — that leaks the answer and
   the agent would "win" by reading the git log instead of reasoning. The bug-id →
   SHA mapping belongs in the fixture only.

   ⚠️ **Surround each bug commit with unrelated commits.** If the bug is always the
   most recent change, the naive baseline scores 100% and the evaluation proves
   nothing. Interleave decoy commits that touch the same files.
3. **Capture the failing stack trace.** Run the app path that triggers it; save the raw trace to `evaluation/fixtures/<bug-id>/stacktrace.txt`.
4. **Write the expected-diagnosis fixture** at `evaluation/fixtures/<bug-id>/expected.json`:
   ```json
   {
     "bug_id": "<bug-id>",
     "bug_class": "off-by-one",
     "service": "orders",
     "responsible_commit": "<sha>",
     "responsible_file": "orders/pagination.py",
     "expected_root_cause_keywords": ["index", "range", "off-by-one"],
     "expected_fix_summary": "Use len-1 as the last index / correct the slice bound."
   }
   ```
5. **Register the case** in `evaluation/cases.json` (append `<bug-id>` to the list the runner iterates).
6. **Sanity check** that the injected bug and its fixture are consistent: the stack trace points at `responsible_file`, and `responsible_commit` actually introduced the change (`git show <sha>`).

## Checklist
- [ ] Bug is a single isolated commit; SHA recorded.
- [ ] Bug class not a redundant duplicate of an existing case (unless intentional variant).
- [ ] `stacktrace.txt` captured deterministically.
- [ ] `expected.json` has responsible commit, file, root-cause keywords, and fix summary.
- [ ] Case appended to `evaluation/cases.json`.
- [ ] `git show <sha>` matches what the fixture claims.
