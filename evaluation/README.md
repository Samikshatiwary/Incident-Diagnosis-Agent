# evaluation/ — injected-bug test harness (Week 3)

Measures whether the agent identifies the responsible change, and compares it to a
naive baseline. Build cases with the `inject-bug` skill; run with the `run-eval-harness` skill.

Planned layout:

```
evaluation/
├── run_eval.py                 # runs each case through the real pipeline + baseline, scores vs ground truth
├── baseline.py                 # naive baseline: last 5 commits touching the failing file
├── cases.json                  # list of registered bug-ids
├── fixtures/
│   └── <bug-id>/
│       ├── stacktrace.txt      # deterministic failing trace
│       └── expected.json       # ground truth: responsible commit/file, root-cause keywords, fix
└── results/
    └── .gitkeep                # run outputs land here (gitignored)
```

Metrics: top-1 / top-3 responsible-commit accuracy, responsible-file hit, root-cause
keyword match, confidence-on-correct (calibration), all vs. baseline.
