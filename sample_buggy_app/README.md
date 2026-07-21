# sample_buggy_app/ — evaluation target (Week 3)

A small multi-service app with **real git history**. Deliberately-injected bugs
(one commit each) are the ground truth the agent is scored against.

- This directory becomes **its own git repo** (`git init` here) so the Deploy
  Correlator and Code Context agents can run `git log` / `git show` against real history.
- Add each bug with the `inject-bug` skill: one isolated commit + a matching
  `evaluation/fixtures/<bug-id>/expected.json`.

Target bug classes (aim for 8–10 across different commits):
null/None deref · race condition · bad config change · broken API contract ·
off-by-one · resource leak · wrong env var · timezone bug.
