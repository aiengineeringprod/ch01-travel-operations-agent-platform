"""Authentication routes: demo dev-token issuance (refused in production) and caller identity."""

from __future__ import annotations

from app.api.deps import PrincipalDep, SessionDep, SettingsDep
from app.core.auth import issue_dev_token
from app.core.errors import AppError
from app.db.models import Actor, Tenant
from app.domain.schemas import DevTokenRequest, DevTokenResponse, MeOut, PersonaOut, ProblemDetail
from fastapi import APIRouter

router = APIRouter(prefix="/v1", tags=["auth"])


@router.post(
    "/auth/dev-token",
    response_model=DevTokenResponse,
    summary="Issue a demo token for a fixture persona",
    description="Demo mode only. Returns 404 when AUTH_MODE is not dev or APP_ENV is production. Public endpoint; no bearer token required.",
    responses={404: {"model": ProblemDetail}, 422: {"model": ProblemDetail}},
)
async def dev_token(body: DevTokenRequest, session: SessionDep, settings: SettingsDep) -> DevTokenResponse:
    if not settings.dev_tokens_enabled:
        raise AppError(404, "Not Found", "dev-token-disabled", "Dev tokens are disabled in this environment.")
    from app.seed import PERSONA_ACTOR_IDS

    actor_id = PERSONA_ACTOR_IDS[body.persona]
    actor = await session.get(Actor, actor_id)
    if actor is None:
        raise AppError(404, "Not Found", "persona-not-seeded", "The demo dataset has not been seeded.")
    tenant = await session.get(Tenant, actor.tenant_id)
    token = issue_dev_token(settings, actor_id=actor.id, tenant_id=actor.tenant_id, tenant_kind=tenant.kind, role=actor.role, name=actor.display_name)
    return DevTokenResponse(
        access_token=token,
        expires_in=settings.jwt_ttl_seconds,
        persona=PersonaOut(actor_id=actor.id, display_name=actor.display_name, role=actor.role, tenant_id=actor.tenant_id),
    )


@router.get(
    "/me",
    response_model=MeOut,
    summary="Return the caller's identity, role and tenant",
    responses={401: {"model": ProblemDetail}},
)
async def me(principal: PrincipalDep, session: SessionDep) -> MeOut:
    actor = await session.get(Actor, principal.actor_id)
    name = actor.display_name if actor else principal.display_name
    return MeOut(actor_id=principal.actor_id, display_name=name, role=principal.role, tenant_id=principal.tenant_id, tenant_kind=principal.tenant_kind)

