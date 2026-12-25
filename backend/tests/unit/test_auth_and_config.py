import time
import uuid

import jwt
import pytest
from app.core.auth import decode_token, issue_dev_token
from app.core.config import DEV_ISSUER, Settings
from app.core.errors import AppError

ACTOR = uuid.UUID("00000000-0000-4000-8000-0000000000a1")
TENANT = uuid.UUID("00000000-0000-4000-8000-000000000001")


def dev_settings(**kw):
    base = dict(app_env="test", auth_mode="dev", jwt_secret="dev-only-secret-test-0123456789abcdef", jwt_audience="travel-ops-api")
    base.update(kw)
    return Settings(**base)


def test_dev_token_round_trip_carries_identity():
    s = dev_settings()
    token = issue_dev_token(s, actor_id=ACTOR, tenant_id=TENANT, tenant_kind="traveler", role="traveler", name="Ava")
    principal = decode_token(token, s)
    assert principal.actor_id == ACTOR and principal.tenant_id == TENANT and principal.role == "traveler"
    assert principal.tenant_kind == "traveler"


def test_production_refuses_dev_issuer_and_dev_secret():
    s = dev_settings()
    token = issue_dev_token(s, actor_id=ACTOR, tenant_id=TENANT, tenant_kind="traveler", role="traveler", name="Ava")
    prod = dev_settings(app_env="production")
    with pytest.raises(AppError) as exc:
        decode_token(token, prod)
    assert exc.value.status == 401
    with pytest.raises(AppError):
        issue_dev_token(prod, actor_id=ACTOR, tenant_id=TENANT, tenant_kind="traveler", role="traveler", name="Ava")


def test_production_startup_refuses_dev_auth_mode_and_default_secret():
    with pytest.raises(RuntimeError):
        dev_settings(app_env="production").validate_for_startup()
    with pytest.raises(RuntimeError):
        dev_settings(app_env="production", auth_mode="oidc", oidc_issuer="https://issuer", oidc_jwks_url="https://issuer/jwks").validate_for_startup()


def test_expired_wrong_audience_and_unknown_issuer_are_rejected():
    s = dev_settings()
    now = int(time.time())
    expired = jwt.encode({"iss": DEV_ISSUER, "aud": "travel-ops-api", "sub": str(ACTOR), "tid": str(TENANT), "role": "traveler", "exp": now - 10}, s.jwt_secret, algorithm="HS256")
    wrong_aud = jwt.encode({"iss": DEV_ISSUER, "aud": "other", "sub": str(ACTOR), "tid": str(TENANT), "role": "traveler", "exp": now + 60}, s.jwt_secret, algorithm="HS256")
    unknown = jwt.encode({"iss": "https://evil.example", "aud": "travel-ops-api", "sub": str(ACTOR), "tid": str(TENANT), "role": "traveler", "exp": now + 60}, s.jwt_secret, algorithm="HS256")
    for token in (expired, wrong_aud, unknown, "not-a-jwt"):
        with pytest.raises(AppError):
            decode_token(token, s)


def test_tampered_signature_is_rejected():
    s = dev_settings()
    token = issue_dev_token(s, actor_id=ACTOR, tenant_id=TENANT, tenant_kind="traveler", role="traveler", name="Ava")
    with pytest.raises(AppError):
        decode_token(token, dev_settings(jwt_secret="another-secret-entirely-0123456789abcdef"))
