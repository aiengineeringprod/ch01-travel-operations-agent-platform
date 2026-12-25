# Feature flags

Every capability that is disabled, simulated or needs an external account is an explicit `FEATURE_<NAME>` flag.
The central definition is `backend/app/core/features.py`. The live state is served without authentication at
`GET /v1/platform/features` (names and states only; no values), and the Approvals page shows the mode it is in.

## Rules

- **Default OFF.** With no `FEATURE_*` variables set, the platform runs the phase-1 behaviour.
- **Accepted values:** `on` / `off`, also `true`/`false`, `1`/`0`, `yes`/`no`, `enabled`/`disabled` (case-insensitive).
  Any other value fails startup with `malformed value`.
- **Unknown flags fail startup.** A `FEATURE_` variable that names no known flag (for example a typo) refuses to start.
- **Requirements are enforced.** A flag that needs an external account or endpoint refuses startup when that
  configuration is missing, so an enabled flag can never silently fall back to a simulator.
- **Compose demo profile.** `docker-compose.yml` sets `FEATURE_PUBLIC_API_DOCS` and `FEATURE_PUBLIC_METRICS` to `on`
  by default so the local demo has Swagger and metrics. This is a demo convenience, not the code default. Set both
  to `off` for any shared deployment.

## Flags

| Flag | Default | What it enables | What it requires | What remains unverified when ON |
|---|---|---|---|---|
| `FEATURE_OIDC_JWKS` | OFF | RS256 bearer tokens validated against the issuer's JWKS: issuer, audience, expiry, `kid`. Required for `AUTH_MODE=oidc`. Keys cached, refreshed once on an unknown `kid`. Fails closed when the JWKS cannot be fetched. | `OIDC_ISSUER`, `OIDC_JWKS_URL` | Not tested against a live identity provider. Tests use locally generated RSA keys and a mocked JWKS. |
| `FEATURE_AZURE_OPENAI_EMBEDDINGS` | OFF | Azure OpenAI `text-embedding-3-small` for ingestion and search, instead of the hashing embedder (256 dimensions). | `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY` | No live call is made here; the adapter is exercised with an httpx mock transport. Vectors from the hashing embedder must be re-ingested before switching. |
| `FEATURE_AZURE_OPENAI_CHAT` | OFF | Azure OpenAI chat behind the `LLMClient` interface, instead of the deterministic fake. Retries are disabled so a failure is never paid for twice. | `AZURE_OPENAI_ENDPOINT`, `AZURE_OPENAI_API_KEY`, `AZURE_OPENAI_CHAT_DEPLOYMENT` | Output quality and latency are not evaluated. Untrusted blocks are stripped before the model sees the text. |
| `FEATURE_OTEL_EXPORTER` | OFF | Batch OTLP/HTTP export of the spans the API already creates, to `<endpoint>/v1/traces`. | `OTEL_EXPORTER_OTLP_ENDPOINT` | No collector runs in this repository. Export is tested with an in-memory exporter. Span attributes are not reviewed for personal data. |
| `FEATURE_RLS` | OFF | PostgreSQL row-level security on every table with a `tenant_id` column. The tenant is bound per transaction (`set_config('app.tenant_id', …, true)`). Without a tenant the policy returns no rows. | A non-superuser database role without `BYPASSRLS` (checked at startup) | Verified by integration tests with `SET LOCAL ROLE`. The compose stack connects as the superuser, so RLS cannot be enabled there. Internal paths without a tenant (for example supplier events) see no rows when RLS is ON. |
| `FEATURE_SHARED_RATE_LIMIT` | OFF | Fixed-window limiter in Redis (`INCR` plus TTL) shared by every replica. Fails open and logs an error when Redis is unreachable. | `REDIS_URL` | Unit tests use a fake client. No multi-replica load test was run. Start Redis with `docker compose --profile shared-rate-limit up -d`. |
| `FEATURE_ONE_CLICK_EXECUTE` | OFF | Approvals page: approve and execute in one click. OFF: approve issues the single-use token, then a separate **Execute with this token** step runs. | none | UI behaviour only. The API keeps approve and execute as separate calls in both modes. |
| `FEATURE_REFUND_EXECUTION` | OFF | `POST /v1/operations/{id}/refund-request` (404 when OFF), a supervisor-approved refund operation, and the `refund_booking` tool (REST and MCP). Sandbox ledger only. | none | No payment provider is contacted. Refund of a real payment is not implemented. |
| `FEATURE_REQUIRE_DB_TLS` | OFF | Startup refuses a `DATABASE_URL` without `sslmode=require`, `verify-ca` or `verify-full`. | `DATABASE_URL` with TLS | Checks the URL setting only. The server certificate chain is not verified here. |
| `FEATURE_PUBLIC_API_DOCS` | OFF | Serves Swagger UI at `/docs` and `/openapi.json`. OFF returns 404 for both. | none | No extra authentication is added to these routes when ON. |
| `FEATURE_PUBLIC_METRICS` | OFF | Serves Prometheus `/metrics` without a token. OFF serves it only to `Authorization: Bearer <METRICS_TOKEN>` (token at least 32 characters in production). Otherwise 404. | none (`METRICS_TOKEN` optional) | No scrape pipeline is configured here. |

## Production guards

`Settings.startup_problems()` (`backend/app/core/config.py`) lists every reason the API must not start. With
`APP_ENV=production` it refuses:

- `AUTH_MODE=dev` (demo tokens) and any `AUTH_MODE` other than `dev` or `oidc`;
- `AUTH_MODE=oidc` without `FEATURE_OIDC_JWKS=on`;
- a `JWT_SECRET` that starts with `dev-only-`, contains a placeholder marker (`change-me`, `changeme`, `example`,
  `placeholder`), or is shorter than 32 characters;
- a `DATABASE_URL` with no password, the default `travel` password, or a placeholder password;
- a `METRICS_TOKEN` shorter than 32 characters when set;
- any flag that is ON without its configuration, in every environment;
- `FEATURE_REQUIRE_DB_TLS=on` without a verified-TLS `sslmode`.

Each refusal has a test in `backend/tests/unit/test_startup_guards.py`.

## Adding a flag

1. Add a `FlagSpec` to `FLAGS` in `backend/app/core/features.py` with its `requires` and `unverified` text.
2. Gate the code path on `settings.features.on("NAME")`. Default behaviour must be unchanged when OFF.
3. Add the variable to `.env.example`, to the `x-feature-env` block in `docker-compose.yml`, and to the table above.
4. Test both states: OFF keeps the current behaviour, ON takes the new path through a fake or mock transport.
