# Intelligent Travel Operations Platform

A bounded, multi-agent travel operations system (Chapter 01 companion project). It turns a traveller request into a typed trip brief, checks supplier snapshots and versioned policy, asks a human to choose, requires a single-use approval before any sandbox booking, handles disruptions, and keeps an audit trail. Everything runs on deterministic synthetic fixtures. No real supplier, payment provider or customer data is used.

> Status: demo implementation with feature-flagged production hardening (phase 2). It is not deployed to Azure and is **not production ready**. See [Production readiness](docs/production-readiness.md) and [Known limitations](#known-limitations).

## Quickstart (Docker Compose)

Prerequisites: Docker Desktop (or Docker Engine with the Compose v2 plugin).

```bash
cp .env.example .env          # then edit POSTGRES_PASSWORD (local only; never commit .env)
docker compose up -d --build  # builds api, mcp, web; starts postgres (pgvector) with health checks
docker compose ps             # wait until every service shows (healthy)
```

Optional: the shared rate-limit store (Redis) runs only with its profile, and only matters with `FEATURE_SHARED_RATE_LIMIT=on`:

```bash
docker compose --profile shared-rate-limit up -d redis
```

Then open:

| What | URL |
|---|---|
| Web app (React UI) | http://localhost:3001 |
| Swagger UI (through the web proxy) | http://localhost:3001/api/docs (`FEATURE_PUBLIC_API_DOCS`, on in the demo profile) |
| Swagger UI (API port) | http://localhost:8001/docs |
| OpenAPI JSON | http://localhost:8001/openapi.json |
| Feature flag states (no secrets) | http://localhost:8001/v1/platform/features |
| MCP server (streamable HTTP) | http://localhost:9001/mcp (health: `/healthz`) |
| PostgreSQL (host port) | localhost:5501, database `travel` |

On first start the API container runs `alembic upgrade head`, the idempotent seed (`python -m app.seed`, which also runs one ingestion pass) and then starts Uvicorn.

Sign in with a demo persona (the login page lists them): **Traveler A**, **Traveler B**, **Coordinator (Acme)** and **Supervisor (Acme)**. Demo tokens are issued by `POST /v1/auth/dev-token` and are refused when `APP_ENV=production`. The web container listens on port 8080 inside the container, as an unprivileged user; the host port stays `WEB_PORT` (3001).

Stop and reset:

```bash
docker compose down        # keep data
docker compose down -v     # remove the pgdata volume and start clean next time
```

## Screenshots

Captured from the running stack with `scripts/capture_screenshots.py` (Playwright, Chromium).

| Screen | |
|---|---|
| Sign-in with demo personas | ![Login](docs/screenshots/01-login.png) |
| Dashboard with live counters and architecture infographic | ![Dashboard](docs/screenshots/02-dashboard.png) |
| Trip request form | ![Trip requests](docs/screenshots/03-trip-requests.png) |
| Primary workflow stepper, typed brief, evidence | ![Trip workflow](docs/screenshots/04-trip-workflow.png) |
| Booked trip with timeline | ![Booked trip timeline](docs/screenshots/05-booked-trip-timeline.png) |
| Approval gate (single-use token shown once) | ![Approval gate](docs/screenshots/06-approval-gate.png) |
| Operations with state badges, including unknown outcome | ![Operations](docs/screenshots/07-operations-states.png) |
| Audit log (supervisor) | ![Audit](docs/screenshots/08-audit.png) |
| Disruptions: events and proposals | ![Disruptions](docs/screenshots/09-disruptions.png) |
| Ingestion runs and cited knowledge search | ![Ingestion](docs/screenshots/10-ingestion.png) |
| Knowledge Base: Term glossary | ![Glossary](docs/screenshots/11-kb-glossary.png) |
| Knowledge Base: About this Project | ![About](docs/screenshots/12-kb-about.png) |
| Knowledge Base: Tools & Frameworks | ![Tools](docs/screenshots/13-kb-tools-frameworks.png) |
| Knowledge Base: Explain the Code | ![Explain the code](docs/screenshots/14-kb-explain-code.png) |
| Knowledge Base: API Reference | ![API reference](docs/screenshots/15-kb-api-reference.png) |
| Knowledge Base: Check My Understanding | ![Check my understanding](docs/screenshots/16-kb-check-my-understanding.png) |
| Swagger UI | ![Swagger UI](docs/screenshots/17-swagger-ui.png) |

## What the system does

Primary workflow: traveller request, typed trip brief (missing mandatory constraints are listed as unknowns, never invented), retrieval of cited policy and supplier notes from pgvector, planner options from stored supplier snapshots, policy checks against a versioned rule, traveller selection, approval, sandbox booking, verification, itinerary ledger update and notification.

Disruption workflow: a supplier or weather event is ingested idempotently, the disruption monitor finds affected segments, the rebooking agent proposes alternatives, and each proposal becomes a PROPOSED operation that waits for approval.

Agents (one file each in `backend/app/agents/`): Intent & Preference, Itinerary Planner, Policy & Eligibility, Disruption Monitor, Rebooking Coordinator, Customer Communications.

Orchestration: a LangGraph state graph (`backend/app/workflows/trip_graph.py`) with two interrupts (traveller selection, approval gate). Its state is checkpointed in PostgreSQL, so a paused trip survives restarts.

## Documentation

- [Production readiness checklist (status, evidence, what remains)](docs/production-readiness.md)
- [Feature flags: defaults, requirements, what is unverified](docs/feature-flags.md)
- [Architecture, sequence and data model (Mermaid)](docs/architecture.md)
- [API reference: every endpoint](docs/api.md) (also live in the Knowledge Base and Swagger UI)
- [Threat model (STRIDE)](docs/threat-model.md)
- [Test report: exact commands and counts](docs/test-report.md)
- [Build log: phases, decisions, limitations](docs/build-log.md)
- [Evaluation metrics on the golden dataset](docs/eval-metrics.json)
- [Local load test results (single host, not a capacity claim)](docs/load-test-results.json)

## API examples

```bash
# 1. Demo token for Traveler A
TOKEN=$(curl -s -X POST http://localhost:8001/v1/auth/dev-token \
  -H 'Content-Type: application/json' -d '{"persona":"traveler-a"}' | python3 -c 'import sys,json;print(json.load(sys.stdin)["access_token"])')

# 2. Plan a trip (runs intake, retrieval, planner and policy; pauses for selection)
curl -s -X POST http://localhost:8001/v1/trips/plan -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"request_text":"Trip from Porto to Lisbon from 2027-03-10 to 2027-03-14 budget 1200 EUR for 1 traveler"}'

# 3. Select an option (Idempotency-Key makes retries safe), then approve, then execute with the token
curl -s -X POST "http://localhost:8001/v1/trips/$TRIP/options/$OPTION/select" \
  -H "Authorization: Bearer $TOKEN" -H 'Idempotency-Key: demo-0001'
curl -s -X POST "http://localhost:8001/v1/operations/$OP/approve" -H "Authorization: Bearer $TOKEN"
curl -s -X POST "http://localhost:8001/v1/operations/$OP/execute" -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' -d "{\"approval_token\":\"$APPROVAL_TOKEN\"}"
```

Errors are `application/problem+json` (RFC 9457) with `correlation_id`. Every response carries `X-Correlation-ID`.

## Security boundaries

- Authentication: bearer JWT. Production mode validates RS256 tokens against an OIDC issuer and JWKS. The demo issuer is refused when `APP_ENV=production`, and startup refuses `AUTH_MODE=dev` in production.
- Authorization: role- and attribute-based rules in one policy interface (`backend/app/core/policy.py`). Travellers see their own trips. Cross-tenant and non-owner requests return 404.
- Approvals: single use, bound to the exact operation, parameters hash, amount, currency and expiry. Only a hash of the token is stored. Refunds need a supervisor.
- Tools: every tool is allowlisted with typed input, scopes, timeout and side-effect class. The MCP server re-enforces the same checks.
- Payments: tokenized sandbox references only. Raw card numbers are refused with 422.
- Untrusted content: supplier notes, documents and event payloads are data. They are wrapped in delimiters and cannot approve or book anything.
- Logs and audit: sensitive keys and card-like numbers are redacted.

## Configuration

Set in `.env` (see `.env.example`; compose reads it). Every variable has a default unless marked required.

| Variable | Default | Purpose |
|---|---|---|
| `POSTGRES_PASSWORD` | (required) | Local database password |
| `APP_ENV` | `development` | `production` runs the startup guards (see [feature flags](docs/feature-flags.md#production-guards)) |
| `AUTH_MODE` | `dev` | `dev` (demo tokens) or `oidc` (needs `FEATURE_OIDC_JWKS=on`) |
| `JWT_SECRET` | dev value | Must be at least 32 characters and not a placeholder in production |
| `APPROVAL_TTL_SECONDS` | `900` | Approval token lifetime |
| `SUPPLIER_TIMEOUT_SECONDS` | `2.0` | Timeout that turns a booking into UNKNOWN_OUTCOME |
| `RATE_LIMIT_PER_MINUTE` | `600` | Per-caller limit on mutating requests |
| `API_PORT` / `WEB_PORT` / `MCP_PORT` / `POSTGRES_PORT` | `8001` / `3001` / `9001` / `5501` | Host ports |
| `LOG_LEVEL` | `INFO` | Structured log level |

### Feature flags

Every capability that is disabled, simulated or needs an external account is a `FEATURE_<NAME>` flag. All default
**OFF** in code. Accepted values are `on` and `off` (also `true`/`false`, `1`/`0`). Unknown flags and malformed values
stop the API at startup, and an enabled flag without its external configuration does too.

| Flag | Enables (when ON) | Needs |
|---|---|---|
| `FEATURE_OIDC_JWKS` | RS256 tokens validated against a JWKS | `OIDC_ISSUER`, `OIDC_JWKS_URL` |
| `FEATURE_AZURE_OPENAI_EMBEDDINGS` | Azure OpenAI embeddings for ingestion and search | `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY` |
| `FEATURE_AZURE_OPENAI_CHAT` | Azure OpenAI chat behind the LLM interface | endpoint, key, `AZURE_OPENAI_CHAT_DEPLOYMENT` |
| `FEATURE_OTEL_EXPORTER` | OTLP export of the spans | `OTEL_EXPORTER_OTLP_ENDPOINT` |
| `FEATURE_RLS` | PostgreSQL row-level security per tenant | a non-superuser database role |
| `FEATURE_SHARED_RATE_LIMIT` | Redis rate limit shared by replicas | `REDIS_URL` (compose profile `shared-rate-limit`) |
| `FEATURE_ONE_CLICK_EXECUTE` | Approvals page: approve and execute in one click (OFF: separate steps) | none |
| `FEATURE_REFUND_EXECUTION` | Supervisor-approved refund of a sandbox booking | none |
| `FEATURE_REQUIRE_DB_TLS` | Refuse a database URL without verified TLS | `DATABASE_URL` with `sslmode` |
| `FEATURE_PUBLIC_API_DOCS` | Serve `/docs` and `/openapi.json` | none |
| `FEATURE_PUBLIC_METRICS` | Serve `/metrics` without a token (otherwise `METRICS_TOKEN` as bearer) | none |

The compose demo profile sets `FEATURE_PUBLIC_API_DOCS` and `FEATURE_PUBLIC_METRICS` to `on` so Swagger and metrics work
locally. Set both to `off` for any shared deployment. The full table, including what remains unverified when each flag is
ON, is in [docs/feature-flags.md](docs/feature-flags.md).

## Tests

All test commands run inside the containers, against the real PostgreSQL+pgvector database. With the stack up:

```bash
docker compose run --rm api pytest                        # backend: unit, integration, contract, security, failure, eval, e2e (204 tests)
docker compose run --rm mcp pytest mcp_server/tests       # MCP contract, authorization and approval tests
cd frontend && npm ci && npm test                         # UI component tests (vitest + Testing Library)
docker compose run --rm -v "$PWD/docs:/out" -e EVAL_OUTPUT=/out/eval-metrics.json api pytest tests/eval
```

Counts from the last run are in [docs/test-report.md](docs/test-report.md). The frontend tests run on the host because the image contains only the built bundle. The Playwright capture script runs on the host:

```bash
pip install playwright==1.66.1 && playwright install chromium
python3 scripts/capture_screenshots.py
python3 scripts/generate_api_doc.py        # regenerates docs/api.md from the live OpenAPI document
python3 scripts/generate_code_excerpts.py  # regenerates Explain the Code snippets from source files
python3 scripts/load_test.py --base-url http://localhost:8001   # local load test (p50, p95, error rate)
```

Lint and audits (run on the host with the tools installed): `ruff check backend mcp_server scripts`,
`pip-audit -r <backend/requirements.lock without its file:///app line>`, and `cd frontend && npm audit --omit=dev`.

## Repository layout

```
backend/        FastAPI API, agents, LangGraph orchestrator, tools, ingestion, Alembic migrations, tests
mcp_server/     MCP server (FastMCP): one file per tool group, tests
frontend/       React + Vite + TypeScript UI, nginx image, vitest tests
db/init/        pgvector extension, run once on a new volume
scripts/        Playwright capture, API doc generator, code excerpt generator
deploy/azure/   Bicep: Container Apps, PostgreSQL Flexible Server (VECTOR), Azure OpenAI embeddings
docs/           Architecture, API reference, threat model, test report, build log, screenshots
```

## Known limitations

- Not deployed. `deploy/azure/main.bicep` builds with the Bicep CLI, but nothing was deployed to Azure.
- Sandbox suppliers only. No live supplier, payment or customer system is contacted. Fixtures are synthetic.
- Embeddings default to a deterministic feature-hashing embedder, which is not semantically strong. The Azure OpenAI adapter is implemented but was not exercised live.
- The LLM default is deterministic. Narrative text is templated, and no live model was evaluated.
- Refunds run only when `FEATURE_REFUND_EXECUTION=on`, and only against the sandbox ledger. No payment provider is contacted.
- Rate limiting and the sandbox ledger are per process unless `FEATURE_SHARED_RATE_LIMIT=on`. The shared limiter fails open when Redis is down.
- `FEATURE_RLS` is verified by integration tests only; the compose stack connects as the database superuser.
- Live OIDC, Azure OpenAI and OTLP collector paths are verified with mocks, not against live services.
- `GET /v1/trips` is the slowest read in the local load test (see [test report](docs/test-report.md#6-load-test-local-single-host)).
- Single-node demo: no load test, no HA, no backup verification, no OpenTelemetry exporter configured (spans are created, not exported).
- Security review is limited to the threat model and automated tests. There is no penetration test. Dependency audits (pip-audit, npm audit) ran with zero findings; the container image scan could not run here (see the test report).
