"""OIDC validation behind FEATURE_OIDC_JWKS. Keys are generated locally; the JWKS endpoint is a mock transport."""

import json
import time
import uuid

import httpx
import jwt
import pytest
from app.core.auth import JWKSCache, decode_token
from app.core.config import Settings
from app.core.errors import AppError
from app.core.features import FeatureFlags
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

ISSUER = "https://login.example.org/"
AUDIENCE = "travel-ops-api"
JWKS_URL = "https://login.example.org/keys"
ACTOR = uuid.UUID("00000000-0000-4000-8000-0000000000a1")
TENANT = uuid.UUID("00000000-0000-4000-8000-000000000001")


def _key(kid: str):
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(RSAAlgorithm.to_jwk(private.public_key()))
    jwk.update({"kid": kid, "use": "sig", "alg": "RS256"})
    return private, jwk


def _token(private, kid: str, **overrides) -> str:
    now = int(time.time())
    claims = {"iss": ISSUER, "aud": AUDIENCE, "sub": str(ACTOR), "tid": str(TENANT), "role": "traveler", "name": "Ava", "iat": now, "exp": now + 300}
    claims.update(overrides)
    return jwt.encode(claims, private, algorithm="RS256", headers={"kid": kid})


def _settings(on: bool = True, **kw) -> Settings:
    flags = FeatureFlags.from_env({"FEATURE_OIDC_JWKS": "on"} if on else {})
    base = dict(app_env="test", auth_mode="oidc", features=flags, oidc_issuer=ISSUER, oidc_jwks_url=JWKS_URL, jwt_audience=AUDIENCE)
    base.update(kw)
    return Settings(**base)


class MockJWKS:
    def __init__(self, *keys):
        self.keys = list(keys)
        self.calls = 0
        self.status = 200

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.calls += 1
        if self.status != 200:
            return httpx.Response(self.status)
        return httpx.Response(200, json={"keys": [jwk for _, jwk in self.keys]})

    def cache(self, ttl: int = 300) -> JWKSCache:
        return JWKSCache(JWKS_URL, ttl, transport=httpx.MockTransport(self.handler))


def test_valid_rs256_token_from_a_published_key_is_accepted():
    private, jwk = _key("k1")
    mock = MockJWKS((private, jwk))
    principal = decode_token(_token(private, "k1"), _settings(), jwks=mock.cache())
    assert principal.actor_id == ACTOR and principal.tenant_id == TENANT and principal.role == "traveler"


def test_keys_are_cached_across_tokens():
    private, jwk = _key("k1")
    mock = MockJWKS((private, jwk))
    cache = mock.cache()
    for _ in range(3):
        decode_token(_token(private, "k1"), _settings(), jwks=cache)
    assert mock.calls == 1


def test_key_rotation_is_picked_up_when_an_unknown_kid_appears():
    old_private, old_jwk = _key("old")
    new_private, new_jwk = _key("new")
    mock = MockJWKS((old_private, old_jwk))
    cache = mock.cache()
    decode_token(_token(old_private, "old"), _settings(), jwks=cache)
    mock.keys = [(new_private, new_jwk)]
    principal = decode_token(_token(new_private, "new"), _settings(), jwks=cache)
    assert principal.actor_id == ACTOR
    assert mock.calls == 2


def test_wrong_audience_expired_token_and_wrong_issuer_are_rejected():
    private, jwk = _key("k1")
    cache = MockJWKS((private, jwk)).cache()
    now = int(time.time())
    cases = [
        _token(private, "k1", aud="someone-else"),
        _token(private, "k1", exp=now - 30),
        _token(private, "k1", iss="https://evil.example/"),
    ]
    for token in cases:
        with pytest.raises(AppError) as exc:
            decode_token(token, _settings(), jwks=cache)
        assert exc.value.status == 401


def test_token_signed_by_an_unpublished_key_is_rejected():
    published, jwk = _key("k1")
    attacker, _ = _key("k1")  # same kid, different key material
    cache = MockJWKS((published, jwk)).cache()
    with pytest.raises(AppError) as exc:
        decode_token(_token(attacker, "k1"), _settings(), jwks=cache)
    assert exc.value.slug == "invalid-token"


def test_unknown_kid_is_rejected_after_refresh():
    private, jwk = _key("k1")
    other, _ = _key("k2")
    cache = MockJWKS((private, jwk)).cache()
    with pytest.raises(AppError) as exc:
        decode_token(_token(other, "k2"), _settings(), jwks=cache)
    assert exc.value.slug == "unknown-kid"


def test_hs256_token_from_the_oidc_issuer_is_rejected():
    private, jwk = _key("k1")
    cache = MockJWKS((private, jwk)).cache()
    hs = jwt.encode({"iss": ISSUER, "aud": AUDIENCE, "sub": str(ACTOR), "tid": str(TENANT), "role": "traveler", "exp": int(time.time()) + 60},
                    "shared-secret-0123456789abcdef0123", algorithm="HS256", headers={"kid": "k1"})
    with pytest.raises(AppError) as exc:
        decode_token(hs, _settings(), jwks=cache)
    assert exc.value.slug in {"untrusted-issuer", "invalid-token"}


def test_token_without_kid_is_rejected():
    private, jwk = _key("k1")
    cache = MockJWKS((private, jwk)).cache()
    token = jwt.encode({"iss": ISSUER, "aud": AUDIENCE, "sub": str(ACTOR), "tid": str(TENANT), "role": "traveler", "exp": int(time.time()) + 60},
                       private, algorithm="RS256")
    with pytest.raises(AppError) as exc:
        decode_token(token, _settings(), jwks=cache)
    assert exc.value.slug == "invalid-token"


def test_jwks_outage_fails_closed():
    private, jwk = _key("k1")
    mock = MockJWKS((private, jwk))
    mock.status = 503
    with pytest.raises(AppError) as exc:
        decode_token(_token(private, "k1"), _settings(), jwks=mock.cache())
    assert exc.value.slug == "jwks-unavailable"


def test_flag_off_refuses_oidc_tokens_even_with_a_valid_signature():
    private, jwk = _key("k1")
    cache = MockJWKS((private, jwk)).cache()
    with pytest.raises(AppError) as exc:
        decode_token(_token(private, "k1"), _settings(on=False), jwks=cache)
    assert exc.value.slug == "untrusted-issuer"
