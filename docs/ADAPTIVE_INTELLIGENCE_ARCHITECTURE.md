# Synapse Adaptive Intelligence — Architecture Direction

This document defines a governed extension direction, not permission to make Synapse autonomous or to add an LLM/provider/infrastructure dependency without a milestone decision.

## Objective

Synapse is intended to help people **Think. Learn. Remember. Execute. Evolve.** A progressive system may improve assistance from explicit goals, preferences, feedback, and outcomes while leaving data, permissions, and high-impact decisions under user control.

## Engine responsibilities

| Engine | Responsibility | Required controls |
|---|---|---|
| Learning | Build versioned contextual, episodic, semantic, and procedural user models from permitted observations and explicit feedback | Provenance, confidence, timestamps, relevance, retention, user inspection/correction/deletion, opt-in and privacy boundaries |
| Evaluation | Measure task/workflow success, quality, feedback, cost, latency, and regression against a baseline | Reproducible datasets, attribution, confidence/uncertainty, privacy-safe metrics, no unreviewed production policy changes |
| Evolution | Propose versioned workflow/agent/tool/strategy changes | Explicit proposals, before/after evaluation, authorization, audit, rollback, pause and emergency suspension |
| Experimentation | Compare isolated candidates with baselines | Reproducible runs, isolation from production memory and side effects, defined promotion criteria |
| Governance | Decide which actions and adaptations are allowed | Risk classes, scopes, budgets, user approvals, least privilege, auditability, rollback and kill switch |

The progression is **Observe → Interpret → Evaluate → Propose → Experiment → Govern → Adopt → Monitor → Roll back**. Adoption is an explicit governed step. The system must not change its own permissions, bypass approval, execute arbitrary code, or deploy application/database changes autonomously.

## Data and event ownership

- PostgreSQL remains the durable source of truth for accounts, user-owned workspace data, automation executions, notifications, and future learning/evaluation records.
- Existing `ActivityEvent` records remain a user-facing workspace audit trail; they are not treated as a complete event stream.
- M4 notification events are small versioned domain signals (`event_type`, version 1, user scope, event key and timestamp) projected atomically into the in-app inbox. They do not include user content or secrets and are not a replayable event bus.
- Before a second independent consumer or replay requirement, add a transactional PostgreSQL outbox with stable event ID, schema version, tenant/user scope, occurrence time, correlation/causation identifiers, source entity identifiers, privacy/retention class, and consumer idempotency/offset policy. Keep event creation in the source transaction. Kafka is a later transport option behind the outbox boundary, not a replacement for PostgreSQL truth.
- Execution outcomes are durable in M2-E; future evaluation can consume safe outcome references, not raw action payloads by default. Learning and evaluation reads must be user-scoped and governed separately from execution.
- Current M6 work adds user-owned `LearningSignal`, retrieval evaluation datasets/runs, user-reviewed memory consolidation with composite same-user lineage constraints, and improvement proposals with decision events. Signals cover task/automation outcomes, explicit feedback/corrections, labelled retrieval relevance, retrieval evaluation outcomes, AI Workspace context usefulness, and MCP tool-call outcomes. Repeated explicit feedback can surface a possible-preference candidate with evidence and a confirmation requirement; it does not create a saved preference or alter runtime behavior. The Learning UI creates labelled retrieval evaluations and can create a proposal only when a measured candidate improves at least one ranking metric without regressing the others or duplicate rate. Approval and adoption remain separate explicit actions; later evaluations compare against the currently adopted strategy, and rollback remains audited. This creates a reproducible retrieval-quality governance loop, but task/tool outcomes and recurring feedback do not automatically determine retrieval weights. A server-side chat/embedding provider interface and local Ollama adapter support real configured inference, while missing/unavailable provider capabilities fail explicitly. Embeddings are currently computed transiently over at most 100 recent memory candidates per request; no vector index/store is present. Answer/workflow evaluation, live provider verification, and PostgreSQL/browser acceptance remain outstanding.
- The AI Gateway separates user identity/entitlements from shared model infrastructure. Each account's Synapse API key is a high-entropy user credential stored as a digest; Ollama receives neither that key nor the plan. Free users share configured Ollama instances, and PostgreSQL-backed reservations/usage enforce per-user request and concurrency allowances. API keys do not grant MCP permissions. No paid provider route is enabled, and provider failure never routes a free request to a paid model. See `docs/AI_GATEWAY_ARCHITECTURE.md` for implementation details and acceptance gaps.
- The integrations area retains read-only search of the official MCP Registry; registry publication is not publisher verification or consent. A partial M5 implementation now uses the official Python SDK v2.4.1 for Streamable HTTP, the multi-user OAuthApp API with encrypted PostgreSQL-backed SDK state, account-scoped connections and tool grants, and per-call approval records consumed by AI Workspace model tool proposals. New tools are denied and all allowed calls require human approval. STDIO remains disabled unless an operator configures a real OS sandbox wrapper. PostgreSQL acceptance, live OAuth/provider verification, production egress restrictions, multi-step continuation/recovery, and Google Workspace workflows remain outstanding; see `docs/MCP_INTEGRATIONS.md`.

## Security and privacy

Memory/context assembly must be purpose-limited and user-controlled. Keep secrets, authentication materials, and unnecessary personal content out of logs and operational events. Preserve source provenance and deletion/retention lineage when deriving memory. Do not infer sensitive characteristics or silently train shared models from private user data. User corrections and deletion requests must propagate to derived records according to an explicit retention policy.

Agent or model output is untrusted input. Tool scopes, allowed actions, budgets, and approval thresholds are enforced by deterministic application code and persisted policy. LangGraph workflows remain separate from the existing deterministic automation worker, with checkpoints and human approval for long-running or high-impact actions.

## Technology adoption decisions

| Technology | M3/M4 need and decision | Future integration point / trigger |
|---|---|---|
| Redis | Not introduced. PostgreSQL already supports durable account/session state, atomic cross-instance login limits, and transactional notifications. No measured cache or coordination bottleneck exists. Redis failure could weaken security if used as a fail-open throttle. | Re-evaluate for measured hot-read caching or ephemeral coordination. Durable authorization and account state remain PostgreSQL-backed; security controls must fail closed if Redis becomes required. |
| Kafka | Not introduced. Current M4 has one in-app projection, same-transaction writes, and no independent high-throughput consumers or replay need. Kafka now adds operational cost and dual-write risk. | Introduce behind a transactional outbox only when multiple independent consumers, replay, partitioned throughput, or decoupled deployment needs are measured. Define partition key/order, delivery semantics, schema evolution, and consumer idempotency first. |
| LangChain | Not introduced for M3/M4 or the current gateway slice. The gateway currently uses narrow chat/embedding protocols and an ordered Ollama pool; MCP tools retain their own SDK authorization and approval boundary. | Re-evaluate for reusable provider/model adapters, document processing, and tool/retrieval components when those needs exceed the existing protocols. Keep provider credentials and model operations out of auth and notification paths. |
| LangGraph | Not introduced. Account lifecycle and in-app notifications are deterministic requests/events, not agent workflows. | Evaluate for a later stateful, checkpointed agent workflow with retries and human-in-the-loop. Keep it separate from M2 deterministic automation execution. |
| Rust | Not introduced. No profiling evidence identifies a performance or memory-management bottleneck. | Consider an isolated component only after profiling and a clear operational boundary justify a second runtime. |

## Roadmap boundaries

- M3 establishes durable identity/session lifecycle and user controls.
- M4 establishes transactional in-app event projections and user-visible delivery state.
- M5 is implementing account-scoped MCP OAuth and tool authorization as a separate integration boundary; it remains unaccepted pending PostgreSQL, live OAuth/provider, and multi-step workflow verification. Provider credentials must not be reused for sign-in, Learning, or notification delivery.
- M6 separately defines user-controlled AI retrieval and quality evaluation.
- Later milestones may add the Learning, Evaluation, Experimentation, Evolution, and Governance engines incrementally. Each needs its own data model, threat/privacy review, measurable acceptance criteria, and user-control model.
- M6 has a partial implementation in the current worktree: lexical/semantic/hybrid retrieval, an AI Workspace context consumer, signal-derived review candidates, persisted retrieval evaluations, and governed strategy adoption/rollback. It remains unaccepted because live provider, PostgreSQL, broader outcome-quality, and browser acceptance evidence is missing.
