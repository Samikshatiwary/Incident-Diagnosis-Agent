---
name: seed-vector-store
description: Seed or re-seed the Chroma vector store with historical resolved incidents so the Historical Incident Agent can retrieve similar past error signatures and their fixes. Use whenever the user wants to populate, refresh, rebuild, or add entries to the historical-incident knowledge base.
---

# Seed the historical-incident vector store

The Historical Incident Agent does RAG over a Chroma collection of past resolved incidents. This skill (re)builds that collection reproducibly from the `HistoricalIncident` records / seed data, so retrieval is deterministic and the eval harness is fair.

## Source of truth
Seed entries live in `backend/agents/seed_data/historical_incidents.json` and are mirrored into the `HistoricalIncident` Postgres table. Each entry:
```json
{
  "error_signature": "TypeError: NoneType has no attribute 'id' in orders.checkout",
  "service": "orders",
  "root_cause": "Cart could be empty when checkout was called after session expiry.",
  "fix_applied": "Guard against empty cart; return 400 before dereferencing.",
  "tags": ["null-deref", "session"]
}
```

## What gets embedded
Embed the **error_signature** (primary retrieval key) plus a compact summary of root_cause. Store `service`, `root_cause`, `fix_applied`, and the source id as metadata so the agent can cite the prior fix.

## Steps
1. **Preconditions.** Chroma service is up (`docker compose --profile agents up -d chroma`) and reachable at the configured host/port. `GEMINI_API_KEY` is set in `backend/.env`. Embeddings go through `agents/llm.py` (never a raw SDK call), same as chat.
2. **Idempotency.** The seeder must be safe to re-run: it should recreate/upsert the collection (e.g. delete-then-create, or upsert by stable id) so re-seeding never duplicates entries.
3. **Run the seeder:**
   ```bash
   python backend/manage.py seed_vector_store
   # or: python backend/agents/seed_vector_store.py
   ```
4. **Verify.** Print the collection count and run one sample query (a known error signature) to confirm the expected past incident comes back top-1.
5. **Keep eval integrity.** Do NOT seed a historical incident that is a near-copy of an injected eval bug's expected answer — that would leak ground truth and inflate accuracy. Keep the knowledge base realistic but distinct from the eval fixtures.

## Checklist
- [ ] Seeder is idempotent (re-running does not duplicate).
- [ ] Embeds error_signature + summary; stores fix/root_cause/service as metadata.
- [ ] Collection count printed; sample query returns a sensible top hit.
- [ ] No leakage of eval-fixture ground truth into the knowledge base.
- [ ] `HistoricalIncident` table and Chroma collection stay in sync.
