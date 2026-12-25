"""Shared FastAPI dependencies: database session, principal, orchestrator and pagination."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Annotated

from app.core.auth import Principal, decode_token
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.session import get_session_factory
from fastapi import Depends, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

bearer = HTTPBearer(auto_error=False, description="Bearer JWT (OIDC in production; dev issuer in demo mode)")


async def db_session() -> AsyncIterator[AsyncSession]:
    async with get_session_factory()() as session:
        yield session


def settings_dep() -> Settings:
    return get_settings()


async def current_principal(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    settings: Annotated[Settings, Depends(settings_dep)],
) -> Principal:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise AppError(401, "Unauthorized", "missing-token", "A bearer token is required.")
    principal = decode_token(credentials.credentials, settings)
    request.state.principal = principal
    return principal


def orchestrator_dep(request: Request):
    return request.app.state.orchestrator


SessionDep = Annotated[AsyncSession, Depends(db_session)]
PrincipalDep = Annotated[Principal, Depends(current_principal)]
OrchestratorDep = Annotated[object, Depends(orchestrator_dep)]
SettingsDep = Annotated[Settings, Depends(settings_dep)]


class Paging:
    def __init__(self, limit: int = Query(20, ge=1, le=100, description="Page size (1-100)"), offset: int = Query(0, ge=0, description="Items to skip")):
        self.limit = limit
        self.offset = offset


PagingDep = Annotated[Paging, Depends(Paging)]
