# Test report

Environment: macOS (Darwin 27.2, Apple Silicon), Docker Desktop with Compose v2, the project's Docker Compose stack
(`docker compose up -d --build`). Phase 2 ran on the same host. Every count below was copied from a real command run in
this phase. Where a command was not run, the section says so.

Commands marked "mounted" ran the test folder from the working tree inside the existing image, because the image
holds the tests as they were at its last build. All other backend runs used the image alone.

## 0. Before and after

| Suite | Phase 1 (before) | Phase 2 (after) | Notes |
|---|---|---|---|
| Backend (`docker compose run --rm api pytest`) | 122 passed | **204 passed**, 0 failed | +82 tests: feature flags, startup guards, OIDC/JWKS, Azure adapters, OTLP and shared rate limit, feature endpoints and refund, RLS |
| MCP (`mcp_server/tests`) | 15 passed | **16 passed**, 0 failed | +1: `refund_booking` in the approval-gated mutation test set |
| Frontend (`npm test`) | 38 passed (7 files) | **41 passed (8 files)**, 0 failed | +3 Approvals tests (default separate execute, one-click ON); the code-excerpt test re-verified |
| Total automated tests | 175 | **261** | |
| Ruff (`ruff check backend mcp_server scripts`) | not run in phase 1 | **All checks passed** | Phase 2 found and fixed an indentation error in `auth.py` introduced during this phase |
| pip-audit on `backend/requirements.lock` | not run in phase 1 | **No known vulnerabilities found** | Run on the lock minus its local-path line (section 5) |
| npm audit `--omit=dev` | not run in phase 1 | **0 vulnerabilities** | |
| Bicep build | passes | passes | Re-built after the Key Vault and identity changes |

Phase 1 counts come from `docs/test-report.md` as it stood before phase 2. The phase 1 MCP run was re-run for this
report. Its first attempt in this phase gave 14 passed, 1 failed, because the stack's Postgres container restarted
during an unrelated `compose run` and the API's pooled connections were stale (`psycopg.errors.AdminShutdown`). The API
was restarted, and the re-run gave 15 passed. That is the phase 1 baseline recorded above.

## 1. Backend, by layer (after)

| Layer | Command (stack up) | Result |
|---|---|---|
| All backend | `docker compose run --rm api pytest -q -p no:cacheprovider` | **204 passed** in 9.88 s (mounted run); **204 passed** in 11.90 s (image only) |
| Unit | `... api pytest tests/unit -q` | 132 passed |
| Integration (real PostgreSQL and pgvector, including the RLS tests) | `... api pytest tests/integration -q` | 10 passed |
| Contract (OpenAPI snapshot, RFC 9457, pagination) | `... api pytest tests/contract -q` | 8 passed |
| Security | `... api pytest tests/security -q` | 24 passed |
| Failure injection | `... api pytest tests/failure -q` | 8 passed |
| End-to-end (primary workflow, failure paths, refund with the flag ON and OFF) | `... api pytest tests/e2e -q` | 15 passed |
| Evaluation (golden dataset; writes `docs/eval-metrics.json`) | `docker compose run --rm -v "$PWD/docs:/out" -e EVAL_OUTPUT=/out/eval-metrics.json --no-deps api pytest tests/eval -q` | 7 passed |

The layer counts (132 + 10 + 8 + 24 + 8 + 15 + 7) add up to 204.

The contract snapshot (`backend/tests/contract/openapi.snapshot.json`) was regenerated with `UPDATE_SNAPSHOT=1`. The
changes are the intended ones: `GET /v1/platform/features` (new), `POST /v1/operations/{operation_id}/refund-request`
(new, 404 when the flag is OFF), and `GET /metrics` (now documents 404).

A first run of the backend suite gave 189 passed and 10 failed. The failures came from three causes, all fixed:
the Compose API container sets the demo profile (docs and metrics ON, `REDIS_URL` set), so tests that assume defaults
need explicit settings; an empty `METRICS_TOKEN` environment variable was treated as configured (a real bug, now
normalised to unset); and a refund test selected a hotel that the corporate policy rejects. The contract snapshot
also needed regenerating.

## 2. MCP (after)

| Layer | Command | Result |
|---|---|---|
| MCP contract, authorization, malformed input, approval-gated booking end to end | `docker compose run --rm --no-deps -v "$PWD/mcp_server/tests:/app/mcp_server/tests" mcp pytest mcp_server/tests -q -p no:cacheprovider` (mounted) | **16 passed**. The end-to-end test called the live API at `http://api:8000`; it did not skip |

## 3. Frontend (after)

| Layer | Command | Result |
|---|---|---|
| Vitest and Testing Library, 8 files | `cd frontend && npm test` | **41 passed**, 0 failed |
| Production build | `cd frontend && npm run build` | passes (`tsc --noEmit`, then the Vite build; a non-fatal directive warning is printed by the bundler) |

The new `approvals-execute.test.tsx` covers both modes of `FEATURE_ONE_CLICK_EXECUTE`: with the flag OFF, approve
issues the token and nothing is executed until the separate **Execute with this token** step; with the flag ON,
approve also executes in the same click.

## 4. Real runs of the production guards and container checks

All output below was produced by running the image against the local stack.

**Startup refusals** (`docker compose run --rm --no-deps <env> api python -c "...validate_for_startup()"`):

| Case | Exit | Message (verbatim, shortened where marked) |
|---|---|---|
| Unknown flag `FEATURE_RLS_TYPO=on` | 1 | `FeatureConfigError: Unknown feature flag FEATURE_RLS_TYPO. Known flags: AZURE_OPENAI_CHAT, ...` |
| Malformed `FEATURE_RLS=maybe` | 1 | `FeatureConfigError: FEATURE_RLS has malformed value 'maybe'; use on or off` |
| `APP_ENV=production` with demo defaults | 1 | `Refusing to start: AUTH_MODE=dev is refused when APP_ENV=production; A production JWT_SECRET must be supplied via the environment (placeholder or default value refused); A production DATABASE_URL must carry a real password (default or placeholder refused)` |
| `FEATURE_OTEL_EXPORTER=on` without its endpoint | 1 | `Refusing to start: FEATURE_OTEL_EXPORTER is ON but OTEL_EXPORTER_OTLP_ENDPOINT is not configured` |
| `AUTH_MODE=oidc` without `FEATURE_OIDC_JWKS` | 1 | `Refusing to start: AUTH_MODE=oidc requires FEATURE_OIDC_JWKS=on` |
| Complete production-style configuration (OIDC on, TLS required, 32+ character secret, real DB password) | 0 | `STARTS: production-style configuration accepted; flags ON = ['OIDC_JWKS', 'REQUIRE_DB_TLS']` |

**Running containers** (`docker inspect` and `docker compose exec`):

| Check | Result |
|---|---|
| API process user | `id -u` = 10001 |
| Write to the API root filesystem | `touch: cannot touch '/app/x': Read-only file system` (exit 1) |
| API host config | `ReadonlyRootfs=true`, `CapDrop=[ALL]`, `SecurityOpt=[no-new-privileges:true]`, `Memory=805306368` (768 MiB) |
| Web user and root filesystem | `user=101:101`, `readonly=true` |
| MCP user and root filesystem | `user=mcpuser`, `readonly=true` |
| Redis (profile `shared-rate-limit`) | `redis-cli ping` returns PONG; `readonly`, capabilities dropped, user 999 |
| Health | `docker compose ps`: postgres, api, mcp, web all `healthy` |
| Secrets in images | `docker image inspect` environment for api, mcp, web: only the Python base image's public GPG key |

**Shared rate limit against the real Redis** (two separate Python processes, limit 2 per minute, same caller key):

```
replica A calls: [True, True]
replica B (fresh process state) call: False
```

The second process saw the first process's count and was refused. Before Redis was started, the same code logged
`shared rate limit unavailable; allowing request` and allowed the request (fail-open, as designed).

**Web proxy:** `GET http://localhost:3001/healthz` returns 200. `GET http://localhost:3001/api/v1/platform/features`
returns the flag report with `enabled = ['PUBLIC_API_DOCS', 'PUBLIC_METRICS']` (the compose demo profile).

## 5. Audits and lint

| Tool | Command | Result |
|---|---|---|
| ruff 0.17.8 | `ruff check backend mcp_server scripts` (configuration: `ruff.toml`) | All checks passed |
| pip-audit 2.10.1 (before the phase 2 dependency change) | `pip-audit -r <lock minus local line>` | No known vulnerabilities found |
| pip-audit 2.10.1 (after) | `pip-audit -r <backend/requirements.lock minus local line>` | No known vulnerabilities found |
| npm audit | `cd frontend && npm audit --omit=dev` | found 0 vulnerabilities (info 0, low 0, moderate 0, high 0, critical 0) |
| Docker Scout | `docker scout cves --only-severity critical,high <api image>` | **Not run.** Docker Scout is installed (v1.18.3) but requires a Docker Hub login, which this build host does not have |
| trivy | `trivy image` | **Not run.** Not installed on this host |

`backend/requirements.lock` ends with a line that names this project by local path (`travel-operations-backend @
file:///app`), and pip-audit cannot resolve that line. The audit therefore ran on a copy without that line, and the CI
workflow does the same. The lock now also includes `opentelemetry-exporter-otlp-proto-http==1.46.2`,
`redis==8.2.1`, and their dependencies (`opentelemetry-proto`, `protobuf`, `googleapis-common-protos`,
`opentelemetry-exporter-otlp-common`, `opentelemetry-exporter-http-transport`, `opentelemetry-exporter-otlp-proto-common`).
Other pins did not move.

## 6. Load test (local, single host)

`scripts/load_test.py`: asyncio and httpx with fixed concurrency 10 for the reads (300 requests each) and 4 for the
write (60 requests), against `http://localhost:8001` (the API's host port), using the traveller-A persona.
These are **local single-host measurements**, taken against the Docker Compose stack on one machine. They are not a
capacity claim for any deployed environment. The database held about 530 traveller-A trips at the end of the runs.

| Endpoint | Run | Requests | p50 ms | p95 ms | Error rate | 429s | Throughput (req/s) |
|---|---|---|---|---|---|---|---|
| GET /v1/trips?limit=20 | 1 | 300 | 525.7 | 720.8 | 0.0 | 0 | 18.3 |
| GET /v1/trips?limit=20 | 2 | 300 | 386.2 | 583.2 | 0.0 | 0 | 24.5 |
| GET /v1/operations?limit=20 | 1 | 300 | 91.8 | 152.9 | 0.0 | 0 | 99.1 |
| GET /v1/operations?limit=20 | 2 | 300 | 133.0 | 195.3 | 0.0 | 0 | 72.4 |
| GET /readyz | 1 | 300 | 10.4 | 35.9 | 0.0 | 0 | 686.0 |
| GET /readyz | 2 | 300 | 14.3 | 77.0 | 0.0 | 0 | 442.4 |
| POST /v1/trips/plan (write, concurrency 4) | 1 | 60 | 63.9 | 78.8 | 0.0 | 0 | 62.1 |
| POST /v1/trips/plan (write, concurrency 4) | 2 | 60 | 75.1 | 90.0 | 0.0 | 0 | 52.4 |

The trip listing is the slow path. It builds the full trip detail for each row, so its cost grows with the number of
trips for the caller. This is recorded as a known issue in [production-readiness.md](production-readiness.md). The
rate limit (600 per minute per caller) was not reached, so the 429 column is zero. Raw JSON for both runs is in
[load-test-results.json](load-test-results.json).

## 7. Screenshots

`python3 scripts/capture_screenshots.py` (Playwright 1.66.1, Chromium) was run against the rebuilt web image. It saved
17 screenshots to `docs/screenshots/`. The approval screen was viewed directly and shows the mode line
"approve, then execute (FEATURE_ONE_CLICK_EXECUTE is OFF)".

## 8. CI workflow

`.github/workflows/ci.yml` runs the same commands as this report, plus ruff, pip-audit, npm audit and the Bicep
build. **It has not been run.** It has never executed on GitHub Actions, and its first run is the only evidence it
will provide.

## 9. What was not verified

- Live OIDC provider, live Azure OpenAI calls, live collector for OTLP, multi-replica Redis under load.
- Row-level security as the compose stack runs it (the stack connects as the superuser, which bypasses RLS). The RLS
  integration tests use a non-superuser probe role instead.
- Any Azure deployment. `deploy/azure/main.bicep` builds; nothing was deployed. The Azure CLI is not installed.
- Container image scanning (Docker Scout needs a login; trivy is not installed).
- Verification of certificate chains for the database TLS setting.
- Penetration test and privacy review.
