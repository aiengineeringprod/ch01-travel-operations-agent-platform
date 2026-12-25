"""Central feature flags. Every disabled or simulated capability is an explicit ``FEATURE_<NAME>`` flag.

Rules (see docs/feature-flags.md):
* Every flag defaults to OFF. With no FEATURE_* variables set, behaviour is the phase-1 baseline.
* Values are ``on``/``off`` (also ``true``/``false``, ``1``/``0``, ``yes``/``no``, ``enabled``/``disabled``).
  Any other value, and any ``FEATURE_`` variable that names no known flag, fails startup.
* A flag that needs an external account or endpoint refuses startup when that configuration is missing.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

from pydantic import BaseModel, Field

PREFIX = "FEATURE_"
_TRUE = {"on", "true", "1", "yes", "enabled"}
_FALSE = {"off", "false", "0", "no", "disabled"}


class FeatureConfigError(ValueError):
    """Raised at startup for unknown, malformed or incomplete feature configuration."""


@dataclass(frozen=True)
class FlagSpec:
    name: str
    summary: str
    # Settings attribute names that must be configured when the flag is ON.
    requires: tuple[str, ...] = ()
    unverified: str = ""


FLAGS: dict[str, FlagSpec] = {
    "OIDC_JWKS": FlagSpec(
        "OIDC_JWKS",
        "Validate RS256 bearer tokens against an OIDC JWKS URL (issuer, audience, expiry, kid). Required for AUTH_MODE=oidc.",
        requires=("oidc_issuer", "oidc_jwks_url"),
        unverified="Not tested against a live identity provider; tests use locally generated keys and a mocked JWKS.",
    ),
    "AZURE_OPENAI_EMBEDDINGS": FlagSpec(
        "AZURE_OPENAI_EMBEDDINGS",
        "Use the Azure OpenAI embedding adapter for ingestion and search instead of the hashing embedder.",
        requires=("azure_openai_endpoint", "azure_openai_api_key"),
        unverified="Live Azure OpenAI calls are not made here; the adapter is exercised with a mock transport. Vectors from the hashing embedder must be re-ingested.",
    ),
    "AZURE_OPENAI_CHAT": FlagSpec(
        "AZURE_OPENAI_CHAT",
        "Use the Azure OpenAI chat adapter behind the LLMClient interface instead of the deterministic fake.",
        requires=("azure_openai_endpoint", "azure_openai_api_key", "azure_openai_chat_deployment"),
        unverified="Live chat quality and latency are not evaluated; the adapter is exercised with a mock transport.",
    ),
    "OTEL_EXPORTER": FlagSpec(
        "OTEL_EXPORTER",
        "Export OpenTelemetry spans over OTLP/HTTP to OTEL_EXPORTER_OTLP_ENDPOINT (in addition to creating spans).",
        requires=("otel_exporter_otlp_endpoint",),
        unverified="No collector runs in this repository; export is tested with an in-memory exporter.",
    ),
    "RLS": FlagSpec(
        "RLS",
        "PostgreSQL row-level security on tenant-scoped tables; the tenant is set per transaction with SET LOCAL app.tenant_id.",
        unverified="Enforced only when the app connects as a non-superuser role without BYPASSRLS (refused at startup otherwise). The compose stack uses the superuser, so RLS is verified by integration tests, not in the compose run.",
    ),
    "SHARED_RATE_LIMIT": FlagSpec(
        "SHARED_RATE_LIMIT",
        "Shared fixed-window rate limiter in Redis (for more than one API replica). Default is the in-process limiter.",
        requires=("redis_url",),
        unverified="Redis is exercised with a fake client in unit tests; no multi-replica load test was run.",
    ),
    "ONE_CLICK_EXECUTE": FlagSpec(
        "ONE_CLICK_EXECUTE",
        "Approvals UI: approve and execute in one click. OFF means approve first, then a separate execute step.",
        unverified="UI behaviour only; the API always keeps approve and execute as separate calls.",
    ),
    "REFUND_EXECUTION": FlagSpec(
        "REFUND_EXECUTION",
        "Allow a supervisor-approved refund of a succeeded sandbox booking (sandbox adapter only, never a real payment).",
        unverified="Sandbox ledger only; no payment provider is contacted.",
    ),
    "REQUIRE_DB_TLS": FlagSpec(
        "REQUIRE_DB_TLS",
        "Refuse startup unless DATABASE_URL carries sslmode=require, verify-ca or verify-full.",
        requires=("database_url",),
        unverified="The TLS setting is checked in the URL; the server certificate chain is not verified here.",
    ),
    "PUBLIC_API_DOCS": FlagSpec(
        "PUBLIC_API_DOCS",
        "Serve Swagger UI, ReDoc and /openapi.json. OFF returns 404 for them (recommended in production).",
        unverified="No additional authentication is added to these routes when the flag is ON.",
    ),
    "PUBLIC_METRICS": FlagSpec(
        "PUBLIC_METRICS",
        "Serve Prometheus /metrics without a token. OFF serves it only to a caller with METRICS_TOKEN as bearer, else 404.",
        unverified="No scrape pipeline is configured in this repository.",
    ),
}

_NAME = re.compile(r"^[A-Z][A-Z0-9_]*$")


def parse_flag(name: str, raw: str) -> bool:
    value = raw.strip().lower()
    if value in _TRUE:
        return True
    if value in _FALSE:
        return False
    raise FeatureConfigError(f"FEATURE_{name} has malformed value {raw!r}; use on or off")


class FeatureFlags(BaseModel):
    """Immutable view of every flag. Unset flags are OFF."""

    model_config = {"frozen": True}

    values: dict[str, bool] = Field(default_factory=lambda: {name: False for name in FLAGS})

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> FeatureFlags:
        values = {name: False for name in FLAGS}
        for key, raw in env.items():
            if not key.startswith(PREFIX):
                continue
            name = key[len(PREFIX):]
            if not _NAME.match(name) or name not in FLAGS:
                raise FeatureConfigError(f"Unknown feature flag {key}. Known flags: {', '.join(sorted(FLAGS))}")
            values[name] = parse_flag(name, raw)
        return cls(values=values)

    def on(self, name: str) -> bool:
        if name not in FLAGS:
            raise KeyError(name)
        return self.values[name]

    @property
    def enabled_names(self) -> list[str]:
        return sorted(name for name, on in self.values.items() if on)


def missing_requirements(flags: FeatureFlags, settings) -> list[str]:
    """Return one message per enabled flag whose external configuration is absent."""
    problems: list[str] = []
    for name in flags.enabled_names:
        for attr in FLAGS[name].requires:
            value = getattr(settings, attr, None)
            if not value:
                problems.append(f"FEATURE_{name} is ON but {attr.upper()} is not configured")
    return problems


def describe(flags: FeatureFlags) -> list[dict[str, object]]:
    """Public, secret-free description of every flag (used by GET /v1/platform/features)."""
    return [
        {
            "name": spec.name,
            "env": f"FEATURE_{spec.name}",
            "enabled": flags.on(spec.name),
            "default": False,
            "summary": spec.summary,
            "requires": [attr.upper() for attr in spec.requires],
            "unverified_when_enabled": spec.unverified,
        }
        for spec in FLAGS.values()
    ]
