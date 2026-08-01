# Incident Diagnosis Agent

A multi-agent system that takes a production stack trace and returns a **ranked
root-cause diagnosis with calibrated confidence scores** — correlating the error
against recent commits, the actual source code, and past incidents, instead of a
developer manually digging through logs.

**Measured result: it identifies the responsible commit 88% of the time, versus
38% for the naive baseline.** ([methodology below](#evaluation))

> **Scope boundary, by design:** this system **diagnoses and suggests**. It never
> applies fixes. Deciding what to change in production is a human's call; the
> agent's job is to make that call well-informed.

---

## Why this project

Most AI developer tools generate code or review pull requests — increasingly
commoditized categories. This one targets **production debugging**, which is a
*judgment* problem rather than a *generation* problem: the evidence is ambiguous,
several explanations usually fit, and being confidently wrong is worse than being
honestly uncertain.

That framing drove three decisions that shape the whole codebase:

1. **Every agent's intermediate reasoning is persisted**, not just the final answer.
2. **Confidence is calibrated and measured**, not decorative.
3. **The system is evaluated against ground truth**, not demoed on happy paths.

---

## Architecture

```
POST /api/incidents/  ──►  Postgres (Incident)  ──►  Celery task
                                                        │
                                                        ▼
        LangGraph pipeline — each node persists an AgentStep row:

        Ingest ──► Deploy Correlator ──► Code Context ──► Historical Incident
                                                                │         ▲
                                                                ▼         │ retrieves
                                              Diagnosis ──► Reporter      │ real fixes
                                                        │                 │
                                                        ▼                 │
                              Diagnosis (ranked hypotheses + confidence)  │
                                                        │                 │
GET /api/incidents/<id>/  ◄── status + reasoning trail + diagnosis        │
                                                        │                 │
POST /api/incidents/<id>/feedback/  ──► engineer records the real fix ────┘
                                        (embedded into the knowledge base)
```

### The six agents

| # | Agent | Role | Kind |
|---|---|---|---|
| 1 | **Ingest** | Parses the raw trace into `error_type`, `file`, `function`, `line`, and a normalized `error_signature`. Picks the deepest *application* frame, not framework noise. | LLM |
| 2 | **Deploy Correlator** | Queries git history for commits touching the failing file, plus recent repo-wide history. | Deterministic |
| 3 | **Code Context** | Reads the current source around the failure point and the diffs of candidate commits. | Deterministic |
| 4 | **Historical Incident** | Vector search over past resolved incidents, returning their root causes and applied fixes. | RAG |
| 5 | **Diagnosis** | Weighs all evidence into ranked hypotheses with confidence scores and cited evidence. | LLM |
| 6 | **Reporter** | Writes the human-readable incident report. | LLM |

**Retrieval and judgment are deliberately separated.** Agents 2 and 3 gather facts
and draw no conclusions; only agent 5 decides. This keeps the reasoning trail
auditable — you can see exactly what evidence was available when a conclusion was
reached, and distinguish "the agent reasoned badly" from "the evidence wasn't there".

---

## Tech stack

| Layer | Choice | Why |
|---|---|---|
| API | Django + DRF | Fast to build a modelled, admin-backed API |
| Async | Celery + Redis | Diagnosis takes ~10s; the API can't block on it |
| Database | PostgreSQL | Relational trail (`Incident` → `AgentStep` → `Diagnosis`) + JSONB for agent I/O |
| Orchestration | LangGraph | Typed shared state across a fixed node sequence |
| LLM | Google Gemini | Swappable — see below |
| Vector store | Chroma | Historical incident retrieval |
| Frontend | React + Vite + TypeScript | SPA dashboard for the reasoning trail |
| Infra | Docker Compose | One command to run the whole stack |

**Everything server-side is Python.** LangGraph has no mature JS/Java port, so a
polyglot split would have meant a service boundary between the API and the agent
logic — cost without benefit at this scale. The time saved went into evaluation.

---

## Evaluation

This is the part most similar projects skip, and it's the reason the headline
number means anything.

### Method

`sample_buggy_app/build_repo.py` generates a **real git repository** for a small
multi-service commerce backend, then plants **8 bugs across 8 distinct failure
classes**, each as its own commit. That commit SHA is ground truth.

Two details make the benchmark honest:

- **Bug commits have innocuous messages.** The null-dereference bug is committed
  as `orders: simplify calculate_total` — not `inject null bug`. If the message
  named the fault, the agent could win by grepping the log instead of reasoning.
- **Decoy commits land *after* bugs, touching the same files.** Without this, the
  culprit would always be the most recent change and the naive baseline would
  score 100%, proving nothing.

### The baseline

What a developer does without AI: regex the deepest frame out of the trace, then
look at the last 5 commits touching that file. It deliberately uses **no LLM** —
giving the baseline an AI parser would make it a different system.

### Results

8 cases, 3 consecutive runs, **identical results each time** (temperature 0):

| Metric | Agent | Naive baseline |
|---|---|---|
| **Top-1 commit accuracy** | **88%** (7/8) | **38%** (3/8) |
| Top-3 / top-5 commit accuracy | 88% | 75% |
| Root-cause keyword match | 100% | — |
| Correct file identified | 88% | — |

The agent beats the baseline's *top-5* hit rate (75%) while naming a **single**
commit rather than handing back five candidates.

### Ablation: does historical retrieval actually help?

The pipeline was evaluated before and after the Historical Incident agent went
live, holding everything else constant:

| Metric | 5 agents (no RAG) | 6 agents (RAG live) |
|---|---|---|
| Top-1 commit accuracy | 88% | 88% — **no change** |
| Correct file identified | 75% | **88%** |
| Mean confidence when **wrong** | 0.70 | **0.60** |

Reported as measured rather than as hoped: **retrieval did not improve commit
attribution at all.** It improved file identification and made the system more
appropriately uncertain on the case it gets wrong. That is a real benefit, but
it is not the one the feature was added for — and the harness is what made the
difference visible instead of assumed.

### Calibration

Confidence is only useful if it tracks correctness:

| | Mean confidence |
|---|---|
| When **correct** | **0.95** |
| When **wrong** | **0.60** |

**No incorrect answer exceeded the 0.8 overconfidence threshold.** The system is
measurably less certain when it is wrong — which is the property that makes the
score worth showing a human at 3am.

### The one failure is instructive

`broken-contract-txn-id` is the only case where the **changed file differs from the
crashing file**: `payments/gateway.py` renamed a response key, and
`payments/refunds.py` crashed reading the old one. Every other case has the bug and
the crash colocated.

The agent did not guess. It returned **no responsible commit** and dropped its
confidence to 0.60. A wrong answer at 0.95 would have been a far worse outcome
than an honest abstention — and detecting exactly this is why the harness exists.

### Reproducing

```bash
python sample_buggy_app/build_repo.py                                    # rebuild repo + fixtures
docker compose --profile agents up -d chroma worker                      # vector store + worker
docker compose exec web python manage.py seed_vector_store               # seed the knowledge base
docker compose exec web python /evaluation/run_eval.py --all             # score all cases
```

Results are written to `evaluation/results/latest.json`.

---

## Design decisions worth calling out

**Provider-agnostic LLM layer.** All model access goes through
`backend/agents/llm.py`; no agent imports an SDK. Mid-project the LLM provider
changed from OpenAI to Gemini — **one file changed**, and the six agents were
untouched. That module also handles retry-with-backoff on rate limits, JSON repair,
and truncation detection, so failure handling lives in one place.

**Confidence is constrained by evidence.** The Diagnosis prompt caps confidence at
0.5 when the evidence-gathering agents return nothing, and requires a specific
commit or diff to exceed 0.8. Verified: with agents 2–4 stubbed, the system capped
itself at 0.5 and stated what was missing.

**Failures degrade instead of exploding.** A missing git repo becomes *absent
evidence* (and lower confidence), not a crashed pipeline. The Reporter falls back
to a deterministic template if narrative generation fails, so a formatting error
never discards a computed diagnosis. When a model provider silently changes a
parameter's validity, the LLM layer detects the rejection and retries without the
offending option rather than failing the pipeline.

**A closed feedback loop makes it self-improving.** An engineer records the real
root cause and fix for an incident; that resolution is embedded into the vector
knowledge base, so future similar incidents retrieve a *real* prior fix. The
Historical Incident agent — which the ablation showed contributed little on the
synthetic seed data — gets materially more useful the more the system is used.
Postgres and Chroma are kept in sync, and promotion is idempotent per incident.

**Live progress streams across process boundaries.** The pipeline runs in the
Celery worker, but the browser is connected to the web process. Per-agent progress
is relayed worker → Redis pub/sub → web → browser via Server-Sent Events, so the
dashboard shows each agent light up in real time. It is a pure enhancement layered
over the reasoning trail in Postgres: publishing is best-effort, and the client
falls back to polling if the stream drops, so a lost event never blocks a result.

**Signed webhook ingestion.** Real errors can flow in automatically: `POST
/api/webhooks/sentry/` and `/api/webhooks/generic/` verify an HMAC-SHA256 signature
over the raw request body (constant-time compare) before creating an incident and
dispatching the pipeline. Provider-specific payloads are handled by small
normalizers behind a shared signed-webhook base, so adding a source is one adapter.
An empty secret disables a webhook rather than accepting unsigned traffic.

**Operational analytics.** A dashboard page surfaces recurring-error detection
(incidents grouped by the same normalized error signature the RAG agent searches
on), per-agent latency, by-service breakdowns, and resolution/confidence metrics —
all aggregated in the database, not in Python loops over every row.

**The evaluation harness scores the baseline independently of the agent.** An early
version marked the baseline as a miss whenever the agent errored — which would have
flattered the comparison. Fixed before any numbers were reported.

---

## Limitations

Stated plainly, because a benchmark without caveats isn't trustworthy:

- **8 cases is a small sample.** One case is 12.5 percentage points — don't read
  precision into the difference between 7/8 and 6/8.
- **The bugs are synthetic**, authored to be realistic but not drawn from real
  production incidents.
- **The historical knowledge base starts synthetic** — 10 hand-written prior
  incidents, deliberately covering the same *failure classes* as the benchmark
  but in different services, so no fixture's answer is retrievable. The feedback
  loop grows it with real resolutions over time, but the reported numbers were
  measured on the synthetic seed only.
- **The "correct file" metric is crude.** It substring-matches a filename in the
  diagnosis text, so a correct diagnosis phrased differently can score a miss.
- **Evaluation bypasses HTTP + Celery**, invoking the pipeline directly. The
  transport is exercised by the running app but isn't part of these numbers.
- **Single-model results.** Everything was measured on one Gemini model; no
  cross-model comparison was run.

---

## Repository layout

```
incident-diagnosis-agent/
├── docker-compose.yml
├── backend/                    # Django API + agent pipeline
│   ├── incidents/              # models, serializers, views
│   └── agents/
│       ├── llm.py              # the only module that talks to a model
│       ├── gitrepo.py          # read-only git access
│       ├── graph.py            # LangGraph wiring
│       ├── tasks.py            # Celery entry point
│       └── nodes/              # the six agents
├── frontend/                   # React + Vite + TS dashboard
├── sample_buggy_app/
│   ├── app_spec.py             # app source, decoys, and the 8 bugs
│   └── build_repo.py           # regenerates repo + ground-truth fixtures
├── evaluation/
│   ├── baseline.py             # the naive baseline
│   ├── run_eval.py             # scoring harness
│   └── fixtures/<bug-id>/      # stacktrace.txt + expected.json
└── .claude/skills/             # repeatable project workflows
```

---

## Getting started

Full instructions in [SETUP.md](SETUP.md). Short version:

```bash
cp .env.example .env
cp backend/.env.example backend/.env      # set DJANGO_SECRET_KEY and GEMINI_API_KEY
docker compose up -d --build db redis web
docker compose exec web python manage.py migrate
python sample_buggy_app/build_repo.py
cd frontend && npm install && npm run dev
```

Dashboard at http://localhost:5173, API at http://localhost:8000/api/incidents/.
