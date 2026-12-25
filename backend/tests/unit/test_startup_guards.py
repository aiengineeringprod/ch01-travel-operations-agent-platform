"""Startup refusals. Each refusal below is a production guard or a flag without its configuration."""

import pytest
from app.core.config import Settings
from app.core.features import FeatureFlags

GOOD_SECRET = "a-real-looking-production-secret-0123456789"
GOOD_DB = "postgresql+psycopg://travel_app:Zq8-prod-pass@db.internal:5432/travel?sslmode=require"
# Every optional external setting is stated explicitly so the tests do not depend on the process environment.
ISOLATED = dict(redis_url=None, metrics_token=None, azure_openai_endpoint=None, azure_openai_api_key=None,
                azure_openai_chat_deployment=None, otel_exporter_otlp_endpoint=None)


def prod(**kw):
    base = dict(app_env="production", auth_mode="oidc", jwt_secret=GOOD_SECRET, database_url=GOOD_DB,
                oidc_issuer="https://login.example.org/", oidc_jwks_url="https://login.example.org/keys", **ISOLATED)
    base.update(kw)
    base.setdefault("features", FeatureFlags.from_env({"FEATURE_OIDC_JWKS": "on", "FEATURE_PUBLIC_API_DOCS": "off"}))
    return Settings(**base)


def test_a_complete_production_configuration_may_start():
    assert prod().startup_problems() == []


def test_production_refuses_the_dev_auth_mode():
    problems = Settings(app_env="production", auth_mode="dev", jwt_secret=GOOD_SECRET, database_url=GOOD_DB, **ISOLATED).startup_problems()
    assert any("AUTH_MODE=dev is refused" in p for p in problems)


def test_production_refuses_the_default_dev_secret():
    problems = prod(jwt_secret="dev-only-secret-change-me-0123456789abcdef").startup_problems()
    assert any("JWT_SECRET" in p and "refused" in p for p in problems)


def test_production_refuses_a_placeholder_secret_even_without_the_dev_prefix():
    problems = prod(jwt_secret="change-me-change-me-change-me-0123456789").startup_problems()
    assert any("JWT_SECRET" in p for p in problems)


def test_production_refuses_a_short_jwt_secret():
    problems = prod(jwt_secret="short-secret-0123").startup_problems()
    assert any("at least 32" in p for p in problems)


def test_production_refuses_the_default_database_password():
    problems = prod(database_url="postgresql+psycopg://travel:travel@db.internal:5432/travel?sslmode=require").startup_problems()
    assert any("DATABASE_URL must carry a real password" in p for p in problems)


def test_production_refuses_a_placeholder_database_password():
    problems = prod(database_url="postgresql+psycopg://travel:change-me-local-only@db:5432/travel?sslmode=require").startup_problems()
    assert any("DATABASE_URL must carry a real password" in p for p in problems)


def test_oidc_mode_requires_the_oidc_flag():
    problems = Settings(app_env="test", auth_mode="oidc", oidc_issuer="https://i", oidc_jwks_url="https://i/keys", **ISOLATED).startup_problems()
    assert any("AUTH_MODE=oidc requires FEATURE_OIDC_JWKS=on" in p for p in problems)


def test_unknown_auth_mode_is_refused():
    assert any("AUTH_MODE must be" in p for p in Settings(app_env="test", auth_mode="basic").startup_problems())


def test_require_db_tls_refuses_a_plain_connection():
    flags = FeatureFlags.from_env({"FEATURE_REQUIRE_DB_TLS": "on"})
    problems = Settings(app_env="test", features=flags, database_url="postgresql+psycopg://u:p@h:5432/d", **ISOLATED).startup_problems()
    assert any("REQUIRE_DB_TLS" in p for p in problems)


def test_require_db_tls_accepts_verified_tls():
    flags = FeatureFlags.from_env({"FEATURE_REQUIRE_DB_TLS": "on"})
    problems = Settings(app_env="test", features=flags, database_url=GOOD_DB, **ISOLATED).startup_problems()
    assert problems == []


@pytest.mark.parametrize(
    "flag, extra",
    [
        ("AZURE_OPENAI_EMBEDDINGS", {}),
        ("AZURE_OPENAI_CHAT", {"azure_openai_endpoint": "https://e"}),
        ("OTEL_EXPORTER", {}),
        ("SHARED_RATE_LIMIT", {}),
    ],
)
def test_a_flag_that_needs_an_external_account_refuses_without_it(flag, extra):
    problems = Settings(app_env="test", features=FeatureFlags.from_env({f"FEATURE_{flag}": "on"}), **{**ISOLATED, **extra}).startup_problems()
    assert any(f"FEATURE_{flag} is ON but" in p for p in problems)


def test_metrics_token_must_be_long_enough_in_production():
    assert any("METRICS_TOKEN" in p for p in prod(metrics_token="short").startup_problems())


def test_validate_for_startup_raises_with_every_reason_listed():
    with pytest.raises(RuntimeError) as exc:
        Settings(app_env="production", auth_mode="dev", jwt_secret="dev-only-x", **ISOLATED).validate_for_startup()
    assert "AUTH_MODE=dev" in str(exc.value) and "JWT_SECRET" in str(exc.value)
