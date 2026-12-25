"""Runtime configuration loaded from environment variables (12-factor).

Secrets (database password, JWT secret, Azure OpenAI key, Redis URL, metrics token) are read only from
the environment or a secret manager; nothing secret has a production default.

Capabilities are switched by ``FEATURE_<NAME>`` flags (``app.core.features``), all OFF by default.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from app.core.features import FeatureFlags, missing_requirements
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

DEV_ISSUER = "urn:travel-ops:dev-issuer"
DEV_SECRET_PREFIX = "dev-only-"
PLACEHOLDER_MARKERS = ("change-me", "changeme", "example", "placeholder")
MIN_PRODUCTION_SECRET_LENGTH = 32
FIXTURES_DIR = Path(__file__).resolve().parents[2] / "fixtures"


def db_tls_configured(database_url: str) -> bool:
    """True when the URL asks for an encrypted connection (sslmode require, verify-ca or verify-full)."""
    try:
        sslmode = make_url(database_url).query.get("sslmode", "")
    except Exception:  # noqa: BLE001 - an unparsable URL is not a TLS configuration
        return False
    return sslmode in {"require", "verify-ca", "verify-full"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    app_env: str = "development"  # development | test | production
    database_url: str = "postgresql+psycopg://travel:travel@localhost:5501/travel"

    # Authentication: "dev" issues demo tokens from DEV_ISSUER; "oidc" validates RS256 tokens via JWKS (FEATURE_OIDC_JWKS).
    auth_mode: str = "dev"
    jwt_audience: str = "travel-ops-api"
    jwt_secret: str = "dev-only-secret-change-me-0123456789abcdef"
    jwt_ttl_seconds: int = 3600
    oidc_issuer: str | None = None
    oidc_jwks_url: str | None = None
    oidc_jwks_cache_seconds: int = 300

    # Workflow and approvals
    approval_ttl_seconds: int = 900
    supplier_timeout_seconds: float = 2.0
    rate_limit_per_minute: int = 600
    redis_url: str | None = None  # only read when FEATURE_SHARED_RATE_LIMIT is ON
    metrics_token: str | None = None  # bearer token for /metrics when FEATURE_PUBLIC_METRICS is OFF

    # Azure OpenAI (adapters are used only when their FEATURE_AZURE_OPENAI_* flag is ON)
    embedding_dim: int = 256
    azure_openai_endpoint: str | None = None
    azure_openai_api_key: str | None = None
    azure_openai_api_version: str = "2024-10-21"
    azure_openai_embedding_deployment: str = "text-embedding-3-small"
    azure_openai_chat_deployment: str | None = None

    # Observability
    log_level: str = "INFO"
    otel_enabled: bool = True  # create spans; FEATURE_OTEL_EXPORTER additionally exports them
    otel_exporter_otlp_endpoint: str | None = None

    # Feature flags, read from FEATURE_* environment variables at construction (unknown or malformed values fail).
    features: FeatureFlags = Field(default_factory=lambda: FeatureFlags.from_env(os.environ))

    @field_validator(
        "oidc_issuer", "oidc_jwks_url", "redis_url", "metrics_token", "azure_openai_endpoint", "azure_openai_api_key",
        "azure_openai_chat_deployment", "otel_exporter_otlp_endpoint", mode="before",
    )
    @classmethod
    def _empty_means_unset(cls, value):
        # docker compose passes "" for unset variables; an empty value must count as not configured.
        return None if isinstance(value, str) and not value.strip() else value

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @property
    def dev_tokens_enabled(self) -> bool:
        return self.auth_mode == "dev" and not self.is_production

    def startup_problems(self) -> list[str]:
        """Every reason this configuration must not start. Empty when it may start."""
        problems: list[str] = []
        if self.auth_mode not in {"dev", "oidc"}:
            problems.append(f"AUTH_MODE must be dev or oidc (got {self.auth_mode!r})")
        if self.auth_mode == "oidc" and not self.features.on("OIDC_JWKS"):
            problems.append("AUTH_MODE=oidc requires FEATURE_OIDC_JWKS=on")
        problems.extend(missing_requirements(self.features, self))
        if self.features.on("REQUIRE_DB_TLS") and not db_tls_configured(self.database_url):
            problems.append("FEATURE_REQUIRE_DB_TLS is ON but DATABASE_URL has no sslmode=require|verify-ca|verify-full")

        if self.is_production:
            if self.auth_mode == "dev":
                problems.append("AUTH_MODE=dev is refused when APP_ENV=production")
            if self.jwt_secret.startswith(DEV_SECRET_PREFIX) or any(m in self.jwt_secret.lower() for m in PLACEHOLDER_MARKERS):
                problems.append("A production JWT_SECRET must be supplied via the environment (placeholder or default value refused)")
            elif len(self.jwt_secret) < MIN_PRODUCTION_SECRET_LENGTH:
                problems.append(f"A production JWT_SECRET must be at least {MIN_PRODUCTION_SECRET_LENGTH} characters")
            try:
                password = make_url(self.database_url).password or ""
            except Exception:  # noqa: BLE001
                password = ""
            if password in {"", "travel"} or any(m in password.lower() for m in PLACEHOLDER_MARKERS):
                problems.append("A production DATABASE_URL must carry a real password (default or placeholder refused)")
            if self.metrics_token is not None and len(self.metrics_token) < MIN_PRODUCTION_SECRET_LENGTH:
                problems.append(f"METRICS_TOKEN must be at least {MIN_PRODUCTION_SECRET_LENGTH} characters when set")
        return problems

    def validate_for_startup(self) -> None:
        """Refuse unsafe or incomplete combinations instead of silently running them."""
        problems = self.startup_problems()
        if problems:
            raise RuntimeError("Refusing to start: " + "; ".join(problems))


@lru_cache
def get_settings() -> Settings:
    return Settings()
