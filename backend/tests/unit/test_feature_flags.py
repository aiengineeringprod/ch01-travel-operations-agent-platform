"""Feature flags: default OFF, strict parsing, unknown flags refused, requirements enforced, secret-free report."""

import pytest
from app.core.config import Settings
from app.core.features import FLAGS, FeatureConfigError, FeatureFlags, describe, missing_requirements, parse_flag

SECRET = "super-secret-azure-key-value-123456"


def test_every_flag_defaults_to_off_when_no_feature_variables_are_set():
    flags = FeatureFlags.from_env({"APP_ENV": "test", "DATABASE_URL": "postgresql+psycopg://x"})
    assert flags.enabled_names == []
    assert all(flags.on(name) is False for name in FLAGS)


@pytest.mark.parametrize("raw", ["on", "ON", "true", "1", "yes", "enabled", " On "])
def test_truthy_spellings_turn_a_flag_on(raw):
    assert parse_flag("RLS", raw) is True


@pytest.mark.parametrize("raw", ["off", "false", "0", "no", "disabled"])
def test_falsy_spellings_turn_a_flag_off(raw):
    assert parse_flag("RLS", raw) is False


@pytest.mark.parametrize("raw", ["", "maybe", "2", "onn", "y"])
def test_malformed_values_fail_startup(raw):
    with pytest.raises(FeatureConfigError, match="malformed"):
        FeatureFlags.from_env({"FEATURE_RLS": raw})


def test_unknown_feature_variable_fails_startup():
    with pytest.raises(FeatureConfigError, match="Unknown feature flag FEATURE_NOT_A_FLAG"):
        FeatureFlags.from_env({"FEATURE_NOT_A_FLAG": "on"})


def test_lowercase_or_malformed_names_fail_startup():
    with pytest.raises(FeatureConfigError):
        FeatureFlags.from_env({"FEATURE_rls": "on"})


def test_settings_read_feature_flags_from_the_environment(monkeypatch):
    monkeypatch.setenv("FEATURE_REFUND_EXECUTION", "on")
    settings = Settings(app_env="test")
    assert settings.features.on("REFUND_EXECUTION") is True
    assert settings.features.on("RLS") is False


def test_settings_refuse_an_unknown_flag_at_construction(monkeypatch):
    monkeypatch.setenv("FEATURE_TYPO_RLS", "on")
    with pytest.raises(FeatureConfigError):
        Settings(app_env="test")


def test_enabled_flag_without_its_external_configuration_is_reported():
    flags = FeatureFlags.from_env({"FEATURE_AZURE_OPENAI_EMBEDDINGS": "on", "FEATURE_SHARED_RATE_LIMIT": "on"})
    settings = Settings(app_env="test", features=flags, redis_url=None, azure_openai_endpoint=None, azure_openai_api_key=None)
    problems = missing_requirements(flags, settings)
    assert any("AZURE_OPENAI_ENDPOINT" in p for p in problems)
    assert any("AZURE_OPENAI_API_KEY" in p for p in problems)
    assert any("REDIS_URL" in p for p in problems)


def test_flag_with_configuration_present_has_no_problem():
    flags = FeatureFlags.from_env({"FEATURE_OTEL_EXPORTER": "on"})  # no other flag ON
    settings = Settings(app_env="test", otel_exporter_otlp_endpoint="http://collector:4318", redis_url=None)
    assert missing_requirements(flags, settings) == []


def test_flag_report_is_public_and_contains_no_secret_values():
    flags = FeatureFlags.from_env({"FEATURE_AZURE_OPENAI_EMBEDDINGS": "on"})
    settings = Settings(app_env="test", azure_openai_api_key=SECRET, azure_openai_endpoint="https://example.openai.azure.com", redis_url=None)
    report = describe(settings.model_copy(update={"features": flags}).features)
    text = repr(report)
    assert SECRET not in text
    assert {item["name"] for item in report} == set(FLAGS)
    assert all(item["default"] is False for item in report)
    assert next(i for i in report if i["name"] == "AZURE_OPENAI_EMBEDDINGS")["enabled"] is True
