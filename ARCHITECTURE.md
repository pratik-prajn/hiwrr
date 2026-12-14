# Architecture & Design Decisions

## Constraint / decision in one sentence

A live-session project must be **free, inspectable, stable without network/model access**, while still demonstrating correct agent boundaries, PII redaction, evaluations, refusal and tracing. We therefore use a rule-based **supervisor**, policy-grounded specialists, optional model synthesis, mandatory Pydantic validation and local JSONL observability.

## Pipeline

```mermaid
flowchart TD
    U[Browser or API client] --> V[FastAPI / Pydantic input validation]
    V --> P[Regex PII redaction + optional Microsoft Presidio]
    P --> S{Supervisor / route}
    S -->|Unsafe request| F[Explicit refusal / no tools]
    S -->|Outside scope| O[Scope response / no tools]
    S -->|Payment| PA[Payments specialist]
    S -->|Cards| CA[Cards specialist]
    S -->|KYC| IA[Identity specialist]
    S -->|Account| AA[Accounts specialist]
    S -->|FAQ| QA[Knowledge specialist]
    PA & CA & IA & AA & QA --> T[Read-only allowlisted tools]
    T --> K[Curated policies + synthetic records]
    K --> L{Optional model mode?}
    L -->|offline| D[Fixed policy-backed answer]
    L -->|openai| M[Responses API + bounded retries]
    M -->|timeout / rate limit| Z[Safe degraded fallback]
    M -->|success| G[Schema & safety validation]
    D --> G
    F --> G
    O --> G
    G --> R[Response + server-owned source IDs]
    Z --> R
    R --> J[JSONL metrics / local dashboard]
    R -. redacted spans .-> LS[Optional LangSmith]
    E[41-case evals + pytest + DeepEval adapter] -. tests .-> R
```

### What happens to each request

1. FastAPI rejects malformed or oversized inputs and limits `customer_id` to explicit synthetic-demo IDs.
2. Regex-based masking (optionally extended by Presidio) runs **before** routing, tools, LangSmith, and model calls. Never log or transmit the original message.
3. Supervisor selects a single domain; refusal and out-of-scope responses call **zero tools**.
4. Domain specialist selects a policy by auditable local keyword scoring. Only the payments and card specialists can call corresponding **read-only synthetic lookups**; other agents use policy retrieval alone.
5. The server, not the model, attaches source identifiers `POL-*`, `DEMO-TXN-*` and `DEMO-CARD-*`. An allowlist rejects unknown citations; no sources are fabricated.
6. Offline mode returns the curated answer. Online mode lets an LLM rephrase that approved evidence, with manual bounded retries (two by default) and timeout; errors become explicit `degraded` responses.
7. Output is redacted again, Pydantic validated, checked for citation/scope/forbidden tool invariants and optionally run through Guardrails AI schema validation.
8. The sanitized JSONL audit record stores request ID, route, model, tool names and success flags, status, error code, latency, tokens and known cost. Dashboard computes rolling aggregates. `@traceable` wraps sanitized pipeline substeps when LangSmith is installed and tracing is enabled.

## Decision record / defensible trade-offs

| Decision | Alternative rejected | Why we chose it | Cost of this choice |
|---|---|---|---|
| Transparent keyword supervisor | LLM router or LangGraph orchestrator | No credits, no network, repeatable 41-case tests, no hidden routing hallucination | Novel phrasing and multilingual inputs may misroute; **do not claim LLM-driven routing** |
| Five distinct specialists | Single multipurpose prompt | Enforce specialist-specific tool allowlists and observable ownership | More explicit glue code and duplicated simple behavior |
| One JSON article per policy; **no chunking** | 500-token chunks + embedding/vector DB | Current policies are shorter than a typical chunk and already atomic. Chunking would fragment evidence for no benefit. | Cannot scale to 1,000 PDFs without adding ingestion, 300–500 token chunking trials and retrieval evals |
| Curated references server-side | Model-created citations | Unknown IDs rejected even if model is confident | A citation proves which source was selected, not entailment |
| Optional OpenAI model for answer only | Model for all routes/actions | Limits model's power and demo cost; deterministic routing test is meaningful | Less flexible than autonomous agent planners |
| Pydantic always; Guardrails AI optional | Require heavy validators for all participants | First-run setup is reliable and free; optional genuine integration exists | Default demo does **not** execute Guardrails AI itself |
| Regex privacy first; Presidio opt-in | Require spaCy model at setup | Zero-NLP download for clean clone; optional deeper recognizer | Regex has gaps; Presidio also imperfect |
| JSONL local + optional LangSmith | Hosted tracing only | Readable logs/no API credentials, laptop works offline | Thread-local writer assumes single Uvicorn worker; not multi-host production-safe |
| Bounded retry 0.15s / 0.3s | Infinite retries, blanket try/except | Error recovery is visible with finite attempts; unhandled coding bugs propagate | Transient outages still degrade and online latency increases |
| Unknown cost `null` | Guess pricing or report $0 | Honest cost attribution unless user configures rate | Price must be maintained when model pricing changes |

## Evaluation design

41 authored, version-controlled examples across 7 categories. Each case has an expected route, status, source IDs, exact ordered tool calls and any labeled PII that must be masked. The score report separates: route correctness, schema validity, allowlisted citations, required citations, tool call correctness, refusal correctness and PII masking. **All checks passing on 41 cases is not 100% field accuracy.** Add unseen paraphrases, multilingual inputs, retrieval edge cases and independent graders before claiming generalization.

DeepEval `JsonCorrectnessMetric` can run on the same 41 outputs with no API key. That metric tests formatting only; an LLM judge is NOT part of the current evaluation. The offline eval calls the actual service and writes timestamped JSON results under `evals/results/`.

## LangSmith trace design and cost limits

Decorated spans: `support_pipeline` -> `supervisor_route` / `specialist_answer` plus `model_synthesis` when online. Input texts passed into span wrappers are redacted first. Cloud dashboard uses actual retrieved root runs (`Client.list_runs`), extracting run timestamps, prompt/completion token counts, total_cost if provided, and elapsed time. As of Oct 2026 the `list_runs` method is deprecated with a 2027 migration date; replace with `Client.runs.query` and update the SDK contract before that deadline. The local JSONL dashboard functions without any external dependency.

**Cost is accurate only when both model rates are configured or LangSmith's run has a known total_cost.** Offline rule mode legitimately uses zero LLM tokens. No claim is made about online model cost until a real trace is available.

## Operational constraints and production exit criteria

This is **not** a bank-ready system. A production extension needs: authenticated user tokens and resource authorization; audited integration with payment/CRM systems; regulatory and privacy assessment; secure secret manager; deterministic action approval and idempotency keys; durable log/trace sinks with retention policy; threat modeling and penetration testing; security monitoring; independent regression and adversarial evaluation datasets; versioned bank policy ingestion, retrieval relevance testing, prompt injection testing, model output factuality checks, and explicit disaster/rollback procedures. Never connect live customer data to this training build.
