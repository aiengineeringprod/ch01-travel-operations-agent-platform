"""Bridges MCP tool calls to the shared allowlisted tool registry.

The MCP server is a separate process with its own container. It re-validates the bearer token,
builds the caller's principal, and calls the same registry the API uses, so the authorization
and approval checks cannot be skipped by an MCP client.
"""

from __future__ import annotations

import contextvars
from typing import Any

from app.core.auth import Principal, decode_token
from app.core.config import get_settings
from app.core.errors import AppError
from app.db.session import get_session_factory
from app.embeddings.factory import get_embedder
from app.llm.client import get_llm_client
from app.services.context import RunContext
from app.tools import load_all
from app.tools.registry import invoke
from mcp.server.fastmcp import Context
from pydantic import BaseModel

# Tests inject a principal here; in HTTP mode the principal comes from the Authorization header.
_injected_principal: contextvars.ContextVar[Principal | None] = contextvars.ContextVar("mcp_principal", default=None)
_embedder = None
_llm = None


def inject_principal(principal: Principal | None):
    return _injected_principal.set(principal)


def principal_from_context(ctx: Context | None) -> Principal:
    injected = _injected_principal.get()
    if injected is not None:
        return injected
    request = None
    if ctx is not None:
        try:
            request = ctx.request_context.request
        except (ValueError, AttributeError):
            request = None
    header = request.headers.get("authorization", "") if request is not None else ""
    if not header.lower().startswith("bearer "):
        raise AppError(401, "Unauthorized", "missing-token", "MCP tool calls require a bearer token.")
    return decode_token(header.split(" ", 1)[1], get_settings())


def _shared_clients():
    global _embedder, _llm
    settings = get_settings()
    if _embedder is None:
        _embedder = get_embedder(settings)
    if _llm is None:
        _llm = get_llm_client(settings)
    return _embedder, _llm


async def call_tool(name: str, args: dict[str, Any], principal: Principal, *, internal: bool = False) -> dict[str, Any]:
    load_all()
    embedder, llm = _shared_clients()
    settings = get_settings()
    session_factory = get_session_factory()
    ctx = RunContext(session_factory=session_factory, settings=settings, principal=principal, llm=llm, embedder=embedder, internal_worker=internal)
    async with session_factory() as session:
        result = await invoke(ctx, session, name, args, resource_id=str(args.get("operation_id") or args.get("trip_id") or "-"))
    return result.model_dump(mode="json") if isinstance(result, BaseModel) else dict(result)
