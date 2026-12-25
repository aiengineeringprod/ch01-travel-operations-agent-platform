"""Allowlisted tool registry.

Only tools registered here can run. Each declares input and output schemas, required
scopes, side-effect class, timeout and idempotency. ``invoke`` validates input, checks
scopes, enforces approval for mutations, applies the timeout, validates output and
writes an audit record for every call (success, denial or failure).
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from app.core.audit import record_audit
from app.core.errors import AppError
from app.core.telemetry import TOOL_FAILURES
from app.services.context import RunContext
from pydantic import BaseModel, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger("tools")

ROLE_SCOPES: dict[str, frozenset[str]] = {
    "traveler": frozenset({"trips:read", "trips:write", "bookings:write"}),
    "coordinator": frozenset({"trips:read", "trips:write", "bookings:write", "knowledge:read"}),
    "supervisor": frozenset({"trips:read", "knowledge:read", "bookings:write", "ops:admin"}),
}


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_model: type[BaseModel]
    output_model: type[BaseModel]
    scopes: frozenset[str]
    side_effect: Literal["read", "mutation"]
    timeout_seconds: float
    idempotent: bool
    requires_approval: bool = False
    handler: Callable[[RunContext, AsyncSession, BaseModel], Awaitable[BaseModel]] | None = None
    tags: tuple[str, ...] = field(default_factory=tuple)


class ToolDenied(AppError):
    pass


_REGISTRY: dict[str, ToolSpec] = {}


def register(spec: ToolSpec) -> ToolSpec:
    if spec.name in _REGISTRY:
        raise RuntimeError(f"Duplicate tool registration: {spec.name}")
    if spec.side_effect == "mutation" and not spec.requires_approval:
        raise RuntimeError(f"Mutation tool {spec.name} must require approval")
    _REGISTRY[spec.name] = spec
    return spec


def get_tool(name: str) -> ToolSpec:
    if name not in _REGISTRY:
        raise ToolDenied(403, "Forbidden", "tool-not-allowlisted", f"Tool '{name}' is not on the allowlist.")
    return _REGISTRY[name]


def allowlisted_tools() -> list[ToolSpec]:
    return sorted(_REGISTRY.values(), key=lambda s: s.name)


async def invoke(
    ctx: RunContext,
    session: AsyncSession,
    name: str,
    raw_args: dict[str, Any],
    *,
    resource_id: str = "-",
) -> BaseModel:
    spec = get_tool(name)
    principal = ctx.principal
    granted = ROLE_SCOPES.get(principal.role, frozenset())
    if not spec.scopes <= granted:
        await record_audit(session, principal=principal, action=f"tool.{name}", resource_type="tool", resource_id=resource_id,
                           decision="deny:scope", outcome="denied", details={"required": sorted(spec.scopes)})
        await session.commit()
        TOOL_FAILURES.labels(name, "scope").inc()
        raise ToolDenied(403, "Forbidden", "insufficient-scope", f"Tool '{name}' requires scopes the caller lacks.")

    try:
        args = spec.input_model.model_validate(raw_args)
    except ValidationError as exc:
        TOOL_FAILURES.labels(name, "validation").inc()
        raise AppError(422, "Unprocessable Entity", "tool-input-invalid", f"Invalid input for {name}: {exc.error_count()} error(s)") from exc

    approval_id = getattr(args, "approval_id", None)
    approval_token = getattr(args, "approval_token", None)
    if spec.requires_approval and not (approval_token or (ctx.internal_worker and approval_id)):
        await record_audit(session, principal=principal, action=f"tool.{name}", resource_type="tool", resource_id=resource_id,
                           decision="deny:approval-required", outcome="denied")
        await session.commit()
        TOOL_FAILURES.labels(name, "approval").inc()
        raise ToolDenied(403, "Forbidden", "approval-required", f"Tool '{name}' requires an approval bound to this operation.")

    if spec.handler is None:
        raise RuntimeError(f"Tool {name} has no handler")
    try:
        result = await asyncio.wait_for(spec.handler(ctx, session, args), timeout=spec.timeout_seconds)
    except TimeoutError:
        TOOL_FAILURES.labels(name, "timeout").inc()
        raise
    except AppError:
        raise
    output = spec.output_model.model_validate(result.model_dump() if isinstance(result, BaseModel) else result)
    await record_audit(session, principal=principal, action=f"tool.{name}", resource_type="tool", resource_id=resource_id,
                       decision="allow", outcome="ok", approval_id=_as_uuid(approval_id),
                       details={"side_effect": spec.side_effect, "idempotent": spec.idempotent})
    await session.commit()
    return output


def _as_uuid(value: Any):
    import uuid

    try:
        return uuid.UUID(str(value)) if value else None
    except ValueError:
        return None


def tool_catalogue() -> list[dict[str, Any]]:
    """Machine-readable tool contracts (used by the MCP server and contract tests)."""
    return [
        {
            "name": s.name,
            "description": s.description,
            "side_effect": s.side_effect,
            "requires_approval": s.requires_approval,
            "scopes": sorted(s.scopes),
            "timeout_seconds": s.timeout_seconds,
            "idempotent": s.idempotent,
            "input_schema": s.input_model.model_json_schema(),
            "output_schema": s.output_model.model_json_schema(),
        }
        for s in allowlisted_tools()
    ]
