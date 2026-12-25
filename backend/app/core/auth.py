"""OIDC/JWT authentication and the request principal.

Two modes:
* ``oidc`` (requires FEATURE_OIDC_JWKS=on): RS256 tokens validated against the configured issuer,
  audience, expiry and the key identified by ``kid`` in the JWKS URL.
* ``dev`` (demo only): HS256 tokens minted by ``/v1/auth/dev-token`` for fixture personas.
  The dev issuer is refused outright when ``APP_ENV=production``.
"""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass
from typing import Any

import httpx
import jwt
from app.core.config import DEV_ISSUER, Settings
from app.core.errors import AppError


@dataclass(frozen=True)
class Principal:
    actor_id: uuid.UUID
    tenant_id: uuid.UUID
    tenant_kind: str  # "traveler" | "corporate"
    role: str  # "traveler" | "coordinator" | "supervisor"
    display_name: str

    def has_role(self, *roles: str) -> bool:
        return self.role in roles


def issue_dev_token(
    settings: Settings, *, actor_id: uuid.UUID, tenant_id: uuid.UUID, tenant_kind: str, role: str, name: str
) -> str:
    if not settings.dev_tokens_enabled:
        raise AppError(404, "Not Found", "dev-token-disabled", "Dev tokens are disabled in this environment.")
    now = int(time.time())
    claims = {
        "iss": DEV_ISSUER,
        "aud": settings.jwt_audience,
        "sub": str(actor_id),
        "tid": str(tenant_id),
        "tenant_kind": tenant_kind,
        "role": role,
        "name": name,
        "iat": now,
        "exp": now + settings.jwt_ttl_seconds,
    }
    return jwt.encode(claims, settings.jwt_secret, algorithm="HS256")


class JWKSCache:
    """Fetches and caches the signing keys of one JWKS URL. Unknown ``kid`` values trigger one refresh."""

    def __init__(self, url: str, ttl_seconds: int = 300, transport: httpx.BaseTransport | None = None):
        self.url = url
        self.ttl = ttl_seconds
        self._transport = transport
        self._lock = threading.Lock()
        self._keys: dict[str, Any] = {}
        self._fetched_at = 0.0

    def _refresh(self) -> None:
        with httpx.Client(transport=self._transport, timeout=3.0) as client:
            response = client.get(self.url)
            response.raise_for_status()
            document = response.json()
        keys: dict[str, Any] = {}
        for jwk in document.get("keys", []):
            if jwk.get("kty") == "RSA" and jwk.get("use", "sig") == "sig" and jwk.get("kid"):
                keys[jwk["kid"]] = jwt.PyJWK(jwk).key
        self._keys = keys
        self._fetched_at = time.monotonic()

    def signing_key(self, kid: str) -> Any:
        with self._lock:
            stale = time.monotonic() - self._fetched_at > self.ttl
            if stale or kid not in self._keys:
                try:
                    self._refresh()
                except (httpx.HTTPError, ValueError) as exc:
                    raise AppError(401, "Unauthorized", "jwks-unavailable", "The signing keys could not be fetched.") from exc
            if kid not in self._keys:
                raise AppError(401, "Unauthorized", "unknown-kid", "The token's signing key is not published by the issuer.")
            return self._keys[kid]


_jwks_caches: dict[str, JWKSCache] = {}


def jwks_cache_for(settings: Settings) -> JWKSCache:
    url = settings.oidc_jwks_url or ""
    if url not in _jwks_caches:
        _jwks_caches[url] = JWKSCache(url, settings.oidc_jwks_cache_seconds)
    return _jwks_caches[url]


def decode_token(token: str, settings: Settings, jwks: JWKSCache | None = None) -> Principal:
    try:
        header = jwt.get_unverified_header(token)
        unverified = jwt.decode(token, options={"verify_signature": False})
    except jwt.PyJWTError as exc:
        raise AppError(401, "Unauthorized", "invalid-token", "The bearer token is malformed.") from exc

    issuer = unverified.get("iss")
    issuer_options: dict[str, Any] = {}
    if issuer == DEV_ISSUER:
        if not settings.dev_tokens_enabled:
            raise AppError(401, "Unauthorized", "dev-issuer-refused", "The dev issuer is refused in this environment.")
        key, algorithms = settings.jwt_secret, ["HS256"]
    else:
        if settings.auth_mode != "oidc" or not settings.features.on("OIDC_JWKS") or not settings.oidc_jwks_url or issuer != settings.oidc_issuer:
            raise AppError(401, "Unauthorized", "untrusted-issuer", "The token issuer is not trusted.")
        if header.get("alg") != "RS256":
            raise AppError(401, "Unauthorized", "invalid-token", "Only RS256 tokens are accepted.")
        kid = header.get("kid")
        if not kid:
            raise AppError(401, "Unauthorized", "invalid-token", "The token has no key identifier (kid).")
        key = (jwks or jwks_cache_for(settings)).signing_key(kid)
        algorithms = ["RS256"]
        issuer_options = {"issuer": settings.oidc_issuer}

    try:
        claims = jwt.decode(
            token, key, algorithms=algorithms, audience=settings.jwt_audience, options={"require": ["exp", "sub", "aud"]}, **issuer_options
        )
    except jwt.ExpiredSignatureError as exc:
        raise AppError(401, "Unauthorized", "token-expired", "The bearer token has expired.") from exc
    except jwt.PyJWTError as exc:
        raise AppError(401, "Unauthorized", "invalid-token", "The bearer token failed validation.") from exc

    try:
        tenant_kind = claims.get("tenant_kind", "corporate" if claims.get("role") != "traveler" else "traveler")
        return Principal(
            actor_id=uuid.UUID(claims["sub"]),
            tenant_id=uuid.UUID(claims["tid"]),
            tenant_kind=tenant_kind,
            role=claims["role"],
            display_name=claims.get("name", "user"),
        )
    except (KeyError, ValueError) as exc:
        raise AppError(401, "Unauthorized", "invalid-claims", "Required identity claims are missing.") from exc
