# Architecture

Chapter 01 companion project: a modular monolith (one API process, one MCP process, one PostgreSQL+pgvector database, one static web app). No Kafka, no Kubernetes, no microservice per agent. Agents are logical roles implemented as typed modules inside the API process, and the LangGraph orchestrator owns workflow state.

## 1. Component architecture

```mermaid
flowchart LR
  subgraph Browser
    UI[React UI<br/>Vite + TypeScript + React Router]
  end
  subgraph Compose["docker compose (project travel-operations-agent-platform)"]
    WEB[web: nginx 1.27<br/>static UI, /api proxy]
    API[api: FastAPI + Pydantic v2<br/>routers, problem+json, JWT, rate limit]
    subgraph Core["Modular monolith (app/)"]
      ORCH[LangGraph orchestrator<br/>TripOrchestrator + PostgreSQL checkpointer]
      AG[Agents, one file each<br/>intent, planner, policy,<br/>disruption, rebooking, comms]
      REG[Allowlisted tool registry<br/>scopes, approval, timeout, audit]
      SVC[Services<br/>trips, operations, approvals, disruptions]
      POL[PolicyEngine interface<br/>built-in implementation]
      ING[Ingestion pipeline<br/>load, chunk, embed, store]
      LLM[LLMClient: fake default<br/>Azure OpenAI optional]
      EMB[Embedder: hashing default<br/>Azure OpenAI optional]
    end
    MCP[mcp: FastMCP streamable HTTP<br/>read tools, approval-gated mutations]
    PG[(PostgreSQL 16 + pgvector<br/>domain tables, audit, checkpoints, vectors)]
    SBX[[Tokenized supplier sandbox<br/>flight, hotel, rail adapters<br/>in-database ledger]]
  end
  UI -->|HTTPS /api| WEB
  WEB -->|/api/ proxy| API
  API --> ORCH
  ORCH --> AG
  ORCH --> REG
  AG --> LLM
  REG --> SVC
  SVC --> POL
  REG --> SBX
  ORCH --> ING
  ING --> EMB
  SVC --> PG
  ORCH --> PG
  ING --> PG
  MCP --> REG
  MCP --> PG
  AG -.narrative only.-> LLM
```

Key boundaries:

- The UI never talks to the database. The API is the only writer of domain state.
- The MCP server is a separate process. It re-validates the bearer token and calls the same tool registry, so an MCP client cannot skip scope or approval checks.
- The sandbox is in-process for the demo (its ledger is a PostgreSQL table). Live suppliers are never contacted, and the adapter interface is where a real supplier would plug in.

## 2. Primary workflow sequence

```mermaid
sequenceDiagram
  autonumber
  actor T as Traveler
  participant UI as React UI
  participant API as FastAPI
  participant G as LangGraph
  participant A as Agents
  participant DB as PostgreSQL + pgvector
  participant S as Sandbox supplier
  participant AP as Approver
  T->>UI: Describe trip
  UI->>API: POST /v1/trips/plan
  API->>DB: insert trip (planning)
  API->>G: start thread trip:<id>
  G->>A: intake (typed TripBrief, unknowns listed)
  G->>DB: retrieve cited chunks (pgvector cosine)
  G->>A: planner (catalogue offers only)
  G->>A: policy (versioned rules)
  G->>DB: store options with policy status
  G-->>API: INTERRUPT awaiting_selection
  API-->>UI: TripDetail (awaiting_selection)
  T->>UI: Select option (Idempotency-Key)
  UI->>API: POST /v1/trips/:id/options/:opt/select
  API->>G: resume selection
  G->>DB: propose operation (PROPOSED)
  G-->>API: INTERRUPT approval_gate
  AP->>API: POST /v1/operations/:id/approve
  API->>DB: create approval (hash of token, bound to params, expiry)
  API-->>AP: single-use approval_token (shown once)
  AP->>API: POST /v1/operations/:id/execute {approval_token}
  API->>DB: consume token atomically, state EXECUTING
  API->>S: book (idempotency key), timeout applied
  alt supplier confirms
    S-->>API: reference
    API->>DB: SUCCEEDED, confirmation, trip segment
    API->>G: resume (execution_done)
    G->>A: comms drafts message from stored state
    G->>DB: notification, trip booked
  else supplier timeout
    S--xAPI: no response (may have booked)
    API->>DB: UNKNOWN_OUTCOME (no blind retry)
    API->>DB: reconcile later against sandbox ledger
  end
```

## 3. Operation state machine

```mermaid
stateDiagram-v2
  [*] --> proposed
  proposed --> approved: approve (single-use token)
  proposed --> rejected
  proposed --> cancelled
  approved --> executing: execute with valid token
  approved --> cancelled
  executing --> succeeded: supplier confirmed
  executing --> failed: supplier rejected
  executing --> unknown_outcome: timeout
  unknown_outcome --> succeeded: reconcile finds record
  unknown_outcome --> failed: reconcile finds none
  succeeded --> [*]
  failed --> [*]
  rejected --> [*]
  cancelled --> [*]
```

## 4. Data model

```mermaid
erDiagram
  TENANTS ||--o{ ACTORS : has
  TENANTS ||--o{ TRIPS : owns
  ACTORS ||--o{ TRIPS : requests
  TRIPS ||--o{ TRIP_OPTIONS : offers
  SUPPLIER_OFFERS ||--o{ TRIP_OPTIONS : snapshot
  TRIPS ||--o{ BOOKING_OPERATIONS : has
  TRIP_OPTIONS ||--o{ BOOKING_OPERATIONS : selects
  BOOKING_OPERATIONS ||--o{ OPERATION_TRANSITIONS : records
  BOOKING_OPERATIONS ||--o| APPROVALS : gated_by
  BOOKING_OPERATIONS ||--o| SUPPLIER_CONFIRMATIONS : confirmed_by
  TRIPS ||--o{ TRIP_SEGMENTS : contains
  TRIPS ||--o{ NOTIFICATIONS : receives
  POLICY_RULES }o--|| TENANTS : governs
  DISRUPTION_EVENTS ||--o{ BOOKING_OPERATIONS : triggers
  INGESTION_RUNS ||--o{ DOCUMENT_CHUNKS : produces
  TENANTS ||--o{ AUDIT_EVENTS : scopes
  SANDBOX_BOOKINGS ||--o| SUPPLIER_CONFIRMATIONS : referenced_by
```

Money is `BIGINT amount_minor` plus ISO `currency`. Every tenant-owned table carries `tenant_id`. Versioned configuration uses `(key, version)` unique rows (`policy_rules`). Source provenance lives in `supplier_offers.observed_at` and `citation`. Ingestion time is stored in `document_chunks.ingested_at`, and event time in `disruption_events.event_time`.
