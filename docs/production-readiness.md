# Production readiness checklist

**This project is not production ready.** It is a local demo with feature-flagged capabilities, production guards and
verified checks. Nothing here has run against a live identity provider, Azure subscription, payment system or real
users. Status values:

- **Done**: implemented and verified by the evidence named, in this repository and on this machine.
- **Flagged OFF**: implemented behind a `FEATURE_*` flag that defaults OFF. Tests cover the OFF and ON paths; the ON
  path is not verified against the real external system.
- **Not verifiable here**: needs an account, a network service or a tool that is not available on this build host.

Evidence names refer to files under `backend/tests/`, `frontend/tests/` and `mcp_server/tests/`, or to commands in
[test-report.md](test-report.md). Counts and outputs are in that report.

## 1. Feature flags

| Item | Status | Evidence (test name, command, or file) | What remains in a real environment |
|---|---|---|---|
| Central flag registry; every flag defaults OFF; strict `on`/`off` parsing; unknown `FEATURE_*` names and malformed values fail startup | Done | `unit/test_feature_flags.py` (parsing, default OFF, unknown and malformed refusals); real run: unknown flag and malformed value refused (test-report section 4) | Review the flag list with the operations team before each release |
| Flags that need external configuration refuse startup when it is missing | Done | `unit/test_feature_flags.py::test_enabled_flag_without_its_external_configuration_is_reported`; `unit/test_startup_guards.py::test_a_flag_that_needs_an_external_account_refuses_without_it`; real run: `FEATURE_OTEL_EXPORTER` refused without endpoint | None beyond configuration |
| `FEATURE_OIDC_JWKS`: RS256 validation with issuer, audience, expiry, `kid`; JWKS cached; one refresh on an unknown `kid`; fails closed when the JWKS cannot be fetched | Flagged OFF | `unit/test_oidc_jwks.py` (locally generated RSA keys, mock JWKS; 11 tests including rotation, forged key, HS256 and missing `kid`) | Live identity provider: issuer and audience values, key rotation timing, JWKS availability and cache TTL |
| `FEATURE_AZURE_OPENAI_EMBEDDINGS`: Azure embedder for ingestion and search | Flagged OFF | `unit/test_azure_adapters.py` (httpx mock transport; ingestion and query calls hit only the mock host) | A live call; cost; re-ingestion of all documents (hashing and Azure vectors are not comparable); retrieval quality. No quality claim is made |
| `FEATURE_AZURE_OPENAI_CHAT`: Azure chat behind `LLMClient`, retries disabled | Flagged OFF | `unit/test_azure_adapters.py::test_azure_chat_adapter_returns_the_model_text_from_the_mock_transport` (untrusted block removed before the model sees it) | Live output quality, latency and content filter behaviour; no evaluation was run on a live model |
| `FEATURE_OTEL_EXPORTER`: OTLP/HTTP export of existing spans | Flagged OFF | `unit/test_otel_and_rate_limit.py` (spans created and exported to an in-memory exporter; OTLP exporter wired without sending) | A collector and a backend; span attribute review for personal data |
| `FEATURE_RLS`: PostgreSQL row-level security on every tenant-scoped table, tenant bound per transaction | Flagged OFF | `integration/test_rls.py` against real PostgreSQL with a non-superuser probe role: no tenant means no rows; cross-tenant reads return no rows; the binding is re-applied per transaction; superuser connections refused at startup | The compose stack connects as the superuser, so RLS cannot be enabled there. A dedicated application role (NOBYPASSRLS) and its grants are needed. Internal paths that run without a tenant (for example supplier event ingestion) see no rows when RLS is ON and need a reviewed design |
| `FEATURE_SHARED_RATE_LIMIT`: Redis fixed-window limiter shared by replicas; fails open with an error log | Flagged OFF | `unit/test_otel_and_rate_limit.py` (fake client: shared counts, window reset, TTL, fail-open). Manual check against the real Redis container: a second process saw the first process's count and was refused (test-report section 4) | Multi-replica load test; a decision on fail-open versus fail-closed for the rate limit; Redis high availability |
| `FEATURE_ONE_CLICK_EXECUTE`: Approvals page approve-then-execute, or one click | Done (UI) | `frontend/tests/approvals-execute.test.tsx` (default: approve issues the token and does not execute; execute is a separate step; ON: one click) | Nothing in the API changes; the API always keeps the two calls separate |
| `FEATURE_REFUND_EXECUTION`: supervisor-approved refund of a succeeded sandbox booking | Flagged OFF | `e2e/test_feature_endpoints.py` (OFF: refund request returns 404 `feature-not-enabled`; ON: propose, supervisor approval, execution, single use, idempotent request); `security` suite unchanged and passing | A payment provider and a real refund policy; the sandbox ledger is the only effect |
| `FEATURE_REQUIRE_DB_TLS`: refuse a `DATABASE_URL` without verified TLS | Flagged OFF | `unit/test_startup_guards.py` (plain URL refused; `sslmode=require` accepted) | Server certificate verification (`verify-full` with the CA bundle) is not tested here |
| `FEATURE_PUBLIC_API_DOCS`: `/docs` and `/openapi.json` 404 when OFF | Done (default OFF in code) | `e2e/test_feature_endpoints.py::test_docs_and_openapi_are_404_when_the_docs_flag_is_off` and `..._served_when_..._on` | The compose demo profile turns it ON; a production deployment must leave it OFF. The Knowledge Base API Reference page needs the document and will show an error when it is OFF |
| `FEATURE_PUBLIC_METRICS`: `/metrics` needs the flag or `METRICS_TOKEN` as a bearer token, otherwise 404 | Done (default OFF in code) | `e2e/test_feature_endpoints.py` (404 without flag or token; 200 with the token; 200 with the flag) | A scrape configuration and token rotation |

## 2. Production guards (APP_ENV=production)

| Item | Status | Evidence | What remains in a real environment |
|---|---|---|---|
| Refuse `AUTH_MODE=dev` and the dev issuer | Done | `unit/test_auth_and_config.py`; `unit/test_startup_guards.py::test_production_refuses_the_dev_auth_mode`; real run: refused (test-report section 4) | None |
| Refuse default or placeholder `JWT_SECRET` and short secrets | Done | `unit/test_startup_guards.py` (default, placeholder, under 32 characters); real run: refused | Secret rotation process; the Bicep template takes the secret from a secure parameter |
| Refuse default or placeholder database password | Done | `unit/test_startup_guards.py` (default `travel`, `change-me` placeholder); real run: refused | Password management in a secret store |
| Refuse `AUTH_MODE=oidc` without `FEATURE_OIDC_JWKS` | Done | `unit/test_startup_guards.py::test_oidc_mode_requires_the_oidc_flag`; real run: refused | None |
| Refuse a flag that is ON without its configuration | Done | `unit/test_startup_guards.py` (one test per flag); real run: `FEATURE_OTEL_EXPORTER` refused | None |
| A complete production-style configuration starts | Done | Real run: `docker compose run ... api` with OIDC, TLS and a 32+ character secret: "production-style configuration accepted" (test-report section 4) | A real deployment |
| Redact secrets, personal, financial and health fields in logs and audit | Done | `unit/test_core_utilities.py`, `security/test_leakage_and_replay.py`, re-run after the phase 2 changes (all passing) | A privacy review of the actual data; this is a redaction key list, not a classification |

## 3. Containers and Compose

| Item | Status | Evidence | What remains in a real environment |
|---|---|---|---|
| Non-root users | Done | `docker compose exec api id -u` returns 10001; web runs as 101:101; MCP runs as `mcpuser` (test-report section 4) | None |
| Read-only root filesystem with tmpfs for runtime paths | Done (api, web, mcp, redis) | `docker inspect`: `ReadonlyRootfs=true`; a write to `/app` fails with "Read-only file system" | None |
| Capabilities dropped, no-new-privileges | Done (api, web, mcp, redis) | `docker inspect`: `CapDrop=[ALL]`, `SecurityOpt=[no-new-privileges:true]` | None |
| Resource limits | Done | `deploy.resources.limits` in `docker-compose.yml`; `docker inspect` shows the API memory limit (768 MiB) | Limits were not tuned under production load |
| Health checks retained | Done | `docker compose ps` shows `healthy` for postgres, api, mcp, web | None |
| No secrets in images | Done | `docker image inspect` environment lists only the base image's public GPG key; `.dockerignore` excludes `.env`; secrets are passed at run time | Secret injection through the platform's secret store |
| Image vulnerability scan | Not verifiable here | `docker scout` is installed but requires a Docker Hub login, so it did not run. `trivy` is not installed. No result is claimed | Run `trivy image` or `docker scout cves` in CI with an authenticated account |
| Redis for shared rate limit only behind a profile | Done | `docker compose --profile shared-rate-limit up -d redis`; `redis-cli ping` returns PONG; the service is `user: 999` with the same hardening | Redis persistence and high availability are not configured (persistence is off on purpose) |

## 4. Azure (validated, not deployed)

| Item | Status | Evidence | What remains in a real environment |
|---|---|---|---|
| Bicep builds without errors or warnings | Done | `bicep build deploy/azure/main.bicep` (Bicep CLI 0.49.2), no output on stderr | `az bicep build` and `what-if` in a real subscription (the Azure CLI is not installed here) |
| One user-assigned managed identity per Container App | Done in template | `deploy/azure/main.bicep` (`apiIdentity`, `mcpIdentity`, `webIdentity`) | Deployment and role assignment verification |
| Key Vault holds database URL, JWT secret and OpenAI key; Container Apps read them by identity | Done in template | `deploy/azure/main.bicep` (Key Vault with RBAC and purge protection; `keyVaultUrl` secret references with `identity`; no `listKeys` calls) | Deployment; access reviews; secret rotation runbook |
| PostgreSQL Flexible Server with VECTOR allow-listed and TLS required | Done in template | `azure.extensions = VECTOR` and `require_secure_transport = ON` in `deploy/azure/main.bicep` | Deployment; VNet integration or private endpoints (the server is reachable through its public endpoint in the template) |
| Diagnostic settings for Key Vault and PostgreSQL | Done in template | `kvDiagnostics` and `pgDiagnostics` resources in `deploy/azure/main.bicep` | Log retention policy and alert rules |
| Container Apps environment without a shared key | Done in template | `appLogsConfiguration.destination = azure-monitor` (the template calls no `listKeys`) | Deployment |
| Deploy to Azure | Not verifiable here | No subscription on this build host. Nothing was deployed | Everything in this section |

## 5. Quality and security checks

| Item | Status | Evidence | What remains in a real environment |
|---|---|---|---|
| Backend and MCP tests pass with the phase 2 additions | Done | 204 backend tests and 16 MCP tests (test-report sections 1 and 2) | Run the same commands in CI |
| Frontend tests and production build | Done | 41 vitest tests; `npm run build` passes (test-report section 3) | None |
| Lint (ruff) | Done | `ruff check backend mcp_server scripts` passes; configuration in `ruff.toml` | Formatting is not enforced (`ruff format` would reformat 25 files) |
| Backend dependency audit (pip-audit) | Done | `pip-audit` on the lock file minus its local-path line: "No known vulnerabilities found" (test-report section 5) | Re-run before each release; the local-path line must be handled in CI |
| Frontend production dependency audit (npm audit) | Done | `npm audit --omit=dev`: 0 vulnerabilities (test-report section 5) | Re-run before each release |
| Load test (local, single host) | Done (measured) | `scripts/load_test.py`, two runs, p50 and p95 in test-report section 6 | A capacity test on production-sized infrastructure. The results are local measurements, not capacity claims |
| Performance of `GET /v1/trips` | Known issue | Measured p50 386 to 526 ms against a database holding several hundred trips (test-report section 6). The list builds the full trip detail for each row | Query and eager-loading redesign, then re-measure |
| Read-only and privilege checks | Done | Section 3 above | None |

## 6. Documentation and delivery

| Item | Status | Evidence | What remains in a real environment |
|---|---|---|---|
| Feature flag reference | Done | [feature-flags.md](feature-flags.md) | Keep in step with `backend/app/core/features.py` |
| This checklist | Done | this file | Update each row when its status changes |
| README configuration, feature flags and links | Done | [README](../README.md) | None |
| Build log phase 2 entry | Done | [build-log.md](build-log.md) | None |
| CI workflow (`.github/workflows/ci.yml`) | Written, NOT RUN | Runs the same commands as test-report.md; it has never executed on GitHub Actions | Run it, fix what fails, and treat its first green run as the only evidence |
| Threat model updated for phase 2 controls | Done | [threat-model.md](threat-model.md) | Penetration test; the threat model is a desk review |

## What must still be true before anyone calls this production ready

1. A live OIDC provider issues the tokens, and the JWKS, issuer and audience are verified with them.
2. The API connects as a non-superuser role without BYPASSRLS, with RLS enabled and the internal (tenant-less) paths
   reviewed.
3. The image scan and the CI workflow have run on the real pipeline.
4. The Azure template is deployed to a subscription with private networking, and its backup restore is tested.
5. Load tests run on production-sized infrastructure and the trip listing query is fixed.
6. A penetration test and a privacy review have been completed.
