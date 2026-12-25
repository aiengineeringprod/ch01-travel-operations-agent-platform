# Build log

## Phases

1. **Reconnaissance and design.** Read the PRD (`Chapter_01_travel-operations-agent-platform.md`) and the shared brief. Stack choices: FastAPI with Pydantic v2; SQLAlchemy 2 (async, psycopg 3); Alembic migrations generated against the running database and checked in; PostgreSQL 16 with pgvector; LangChain core and text splitters for documents and embeddings; LangGraph with the PostgreSQL checkpointer for the orchestrator; MCP Python SDK 1.30 (`FastMCP`); React 19 with Vite and React Router. Redis was not added: PostgreSQL is the only store.
2. **Domain foundation.** Pydantic schemas, explicit operation and trip state machines, ORM models with tenant ids, UUID keys, UTC timestamps and integer minor-unit money, versioned policy rules, fixtures (personas, 18 supplier offers, policy versions, two disruption events, four policy and destination documents, six golden scenarios), idempotent seed.
3. **Agent workflow.** One module per agent. Deterministic intent parsing, planner from catalogue snapshots, deterministic policy rules, disruption matching, rebooking proposals, communications refusal to claim success without a reference. LangGraph graph with two interrupts. The fake LLM is the default. The Azure OpenAI chat adapter exists but is unused in tests.
4. **Tools and MCP.** An allowlisted registry (input schema, scopes, timeout, side effect, approval requirement, audit on every call). Read tools and approval-gated mutation tools. The MCP server re-validates the bearer token and calls the same registry. Mutation tools refuse calls without a valid approval token.
5. **User experience.** React UI with the mandated navigation order. Knowledge Base contains Term glossary, About this Project, Tools & Frameworks, Explain the Code (verbatim excerpts generated from source), API Reference (rendered from the live OpenAPI document, plus Swagger UI) and Check My Understanding (last, eight questions).
6. **Evaluation and operations.** Golden evaluation, metrics file, failure injection, Docker Compose with health checks on every service, JSON logs with correlation IDs, Prometheus `/metrics`, OpenTelemetry spans (no exporter configured).
7. **Release preparation.** Clean-build verification of the compose stack, screenshot capture, Bicep build, this documentation set. No git commit, no push, no deployment.

## Decisions

- **Approval flow.** Approving a proposed operation returns a single-use token that is shown once. The UI then calls `POST /execute` with that token. The LangGraph run resumes with `execution_done=true` and drafts the notification. Only a SHA-256 hash of the token is stored. Consumption is an atomic conditional UPDATE. A worker path that executes with an approval id exists in the registry but is only available to the orchestrator's internal context. The API does not expose it.
- **Idempotency.** `Idempotency-Key` on option selection is stored as a unique key per tenant. A repeat with the same trip and option returns the original operation with 200. A key reused for a different option returns 409.
- **Unknown outcomes.** A supplier timeout records UNKNOWN_OUTCOME. The sandbox ledger keeps what it actually received, so reconciliation can find the booking and mark it SUCCEEDED, or find nothing and mark it FAILED. Blind retry is prevented by the state machine.
- **Sandbox.** Adapters for flight, hotel and rail are deterministic, in-process and backed by a PostgreSQL table. Scenario prefixes in `supplier_ref` drive failure injection (`SOLDOUT-`, `TIMEOUT-`).
- **Ingestion.** Load, chunk (600 characters, 60 overlap), embed and store. Content hashes make re-runs idempotent. Default embedder: feature hashing with 256 dimensions. Azure OpenAI `text-embedding-3-small` is an optional adapter that uses the same dimension.
- **Tenancy.** Traveller tenants are personal. The corporate tenant (Acme) has a coordinator and a supervisor. Cross-tenant and non-owner requests return 404.
- **Policy engine.** A plain Python interface (`PolicyEngine`) with a built-in implementation. OPA was not added. Every decision cites a rule id that goes into the audit record.
- **MCP SDK version.** The brief named FastMCP. The PyPI release 2.x renamed it to `MCPServer` and changed the API, so the project pins `mcp==1.30.0`, the latest 1.x release.

## Limitations and remaining risks

- Not deployed. Azure Container Apps, PostgreSQL Flexible Server and Azure OpenAI are described in Bicep and built with the Bicep CLI only.
- The Azure OpenAI adapters (chat and embeddings) are implemented but were not exercised against a live endpoint.
- Synthetic data only. No live supplier, payment or customer system is contacted.
- Embedding quality is low (feature hashing). Retrieval shows the mechanism, not semantic accuracy.
- The LLM is deterministic and templated. The eval tests the deterministic logic.
- Refund approval exists in policy, but no refund execution is implemented.
- Rate limiting and the MCP session state are per process. The LangGraph checkpoint store is shared only through PostgreSQL.
- The OpenTelemetry SDK creates spans, but no exporter or Prometheus/Grafana dashboard is configured.
- Dependency vulnerability scanning and SBOM generation were not run (no scanner is installed on the build host).
- Load testing, backup and restore, disaster recovery and a privacy review were not performed. Do not describe this as production ready.
- The `Tools & Frameworks` versions are maintained by hand. A vitest test checks the frontend rows against `package.json`. The backend rows are not checked by a test; they must be kept in line with `backend/pyproject.toml` manually.
- The `Explain the Code` snippets are regenerated with `scripts/generate_code_excerpts.py`. Re-run it after code changes, because a test checks each snippet verbatim against its file.

## Phase 2: production hardening (feature-flagged)

Scope is the phase 2 brief for this project (`prds/projects/PRODUCTION-HARDENING-BRIEF.md`, section 2 for ch01). Nothing
is committed or pushed. The project is not production ready.

**What changed**

1. **Feature flags.** `backend/app/core/features.py` defines twelve `FEATURE_*` flags, all OFF by default. Unknown names,
   malformed values and flags without their external configuration refuse startup. Reference:
   [feature-flags.md](feature-flags.md). Public state: `GET /v1/platform/features`.
2. **Identity.** `FEATURE_OIDC_JWKS` validates RS256 tokens against a cached JWKS (`kid` required, one refresh on an
   unknown `kid`, fails closed). `AUTH_MODE=oidc` requires the flag.
3. **Azure adapters.** `FEATURE_AZURE_OPENAI_EMBEDDINGS` and `FEATURE_AZURE_OPENAI_CHAT` select the existing adapters.
   The adapters accept an injected HTTP client, so the tests use mock transports. The chat adapter disables retries.
   Phase 1 selected them with `EMBEDDER` and `LLM_PROVIDER`; those settings were removed in favour of the flags.
4. **Telemetry.** `FEATURE_OTEL_EXPORTER` adds a batch OTLP/HTTP exporter to the spans the API already creates.
5. **Row-level security.** Migration `b3e9f1a2c4d6` installs `app_apply_tenant_rls()`. It is idempotent and is run at
   startup only when `FEATURE_RLS` is on. `TenantRepository` records the tenant on the session, and an `after_begin`
   listener binds `app.tenant_id` for each transaction. Startup refuses a superuser or BYPASSRLS connection.
6. **Shared rate limit.** `FEATURE_SHARED_RATE_LIMIT` uses a Redis `INCR` counter per caller and minute. It fails open
   with an error log. Redis is a Compose service behind the `shared-rate-limit` profile.
7. **Approvals UI.** `FEATURE_ONE_CLICK_EXECUTE` (OFF by default) splits approve from execute. Phase 1 approved and
   executed in one click. With the flag OFF, the approve step issues the single-use token and a separate execute step
   consumes it. The API keeps the two calls separate in both modes.
8. **Refunds.** `FEATURE_REFUND_EXECUTION` (OFF by default) adds a refund request for a succeeded booking, supervisor
   approval, the `refund_booking` tool (REST and MCP) and a sandbox refund adapter. Migration `c5f0a2b3d4e7` adds two
   columns to the sandbox ledger. No payment provider is contacted.
9. **Production guards.** `Settings.startup_problems()` lists every refusal for `APP_ENV=production`: dev auth, default
   and placeholder secrets, short secrets, placeholder DB passwords, OIDC without its flag, flags without
   configuration, and plain database connections when TLS is required. An empty environment variable now counts as
   unset. Phase 1 had a real bug here: an empty `METRICS_TOKEN` would have counted as configured.
10. **Docs and metrics.** `/docs` and `/openapi.json` return 404 unless `FEATURE_PUBLIC_API_DOCS` is on. `/metrics`
    returns 404 unless `FEATURE_PUBLIC_METRICS` is on or the caller presents `METRICS_TOKEN` as a bearer token. The compose
    demo profile turns both on.
11. **Containers.** API, MCP, web and Redis run as non-root users with read-only root filesystems, dropped capabilities,
    no-new-privileges and memory and CPU limits. The web container listens on 8080 as uid 101; host port 3001 is
    unchanged. `.dockerignore` excludes `.env`.
12. **Azure template.** `deploy/azure/main.bicep` adds a Key Vault with RBAC and purge protection, one user-assigned
    identity per Container App, Key Vault secret references (no `listKeys`), TLS required on PostgreSQL, the VECTOR
    allow-list kept, the Container Apps environment logging to Azure Monitor, and diagnostic settings for Key Vault and
    PostgreSQL. The template is built, not deployed.
13. **CI.** `.github/workflows/ci.yml` runs the test commands, ruff, pip-audit, npm audit and the Bicep build. It has
    not been run.
14. **Quality.** `ruff.toml` added. The lint run found an indentation error that this phase had introduced in
    `auth.py`; it was fixed before any test run. `scripts/load_test.py` added; results are in
    [load-test-results.json](load-test-results.json).
15. **Corrections to phase 1 documentation.** The Tools & Frameworks page listed the MCP SDK as 2.4.1; the lock and
    `pyproject.toml` pin 1.30.0, and the page now says so. The Explain-the-Code excerpt for `auth.py` and the API
    reference's public-endpoint list were updated to match the code.

**Decisions**

- Flags are read once, at `Settings` construction, from the environment. A bad flag stops the process before it serves
  anything.
- The compose demo profile sets docs and metrics ON. Code defaults stay OFF. A shared deployment must set them OFF.
- RLS is applied by a function that runs only when the flag is on. The migration itself changes no policy, so the
  default stack behaves as before.
- Refunds reuse the cancellation policy for the request and the refund rule (supervisor only) for approval. A refund
  operation has its own idempotency key and its own single-use approval.
- Redis fails open. That keeps an outage of the limiter from becoming an outage of the API. The trade-off needs a
  product decision before any real deployment.
- Redis runs as uid 999 instead of the image's root entrypoint. The entrypoint's privilege drop needs capabilities that
  `cap_drop: ALL` removes.

**Limitations and remaining risks (phase 2)**

- Every external capability in this phase is verified against mocks, a fake client, an in-memory exporter or the local
  Redis container. No live identity provider, Azure endpoint, OTLP collector or multi-replica deployment was used.
- With `FEATURE_RLS` on, internal paths that run without a tenant (for example supplier event ingestion) see no rows.
  They need a reviewed design before RLS can be enabled in production.
- `GET /v1/trips` builds the full trip detail for each row. It is the slowest read in the local load test (p50 386 to
  526 ms against several hundred trips). It was not changed in this phase.
- The API connects as the database superuser in compose, so RLS and the superuser refusal are checked by integration
  tests only.
- The RLS integration test leaves the policies and the probe role `rls_probe_app` in the local database. The superuser
  bypasses them, so the stack is unaffected, but the database state differs from a fresh volume.
- The image scan did not run (Docker Scout needs a login; trivy is not installed).
- The CI workflow has never run.
- The backend Dockerfile still installs from `pyproject.toml`. The lock file records the resolved set but is not used
  by the image build.

