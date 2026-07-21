# agents/ — LangGraph pipeline (Week 2)

This package holds the multi-agent diagnosis pipeline that runs inside a Celery
worker. It is intentionally empty in Week 1.

Planned Week 2 layout (create with the `add-agent-node` skill so the reasoning-trail
contract is enforced):

```
agents/
├── __init__.py
├── state.py            # PipelineState TypedDict shared across nodes
├── graph.py            # builds the LangGraph StateGraph and edges
├── llm.py              # shared OpenAI (GPT-4) client wrapper
├── logging.py          # log_agent_step() -> writes an AgentStep row
├── tasks.py            # Celery task: run_diagnosis_pipeline(incident_id)
├── nodes/
│   ├── ingest.py
│   ├── deploy_correlator.py
│   ├── code_context.py
│   ├── historical_incident.py
│   ├── diagnosis.py
│   └── reporter.py
├── seed_data/
│   └── historical_incidents.json
└── tests/
```

Pipeline order: Ingest → Deploy Correlator → Code Context → Historical Incident → Diagnosis → Reporter.
