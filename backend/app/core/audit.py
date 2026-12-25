"""Audit writer: every tool call and policy decision produces one redacted row."""

from __future__ import annotations

import uuid
from typing import Any

from app.core.auth import Principal
from app.core.errors import correlation_id_var
from app.core.redaction import redact
from app.db.models import AuditEvent
from opentelemetry import trace
from sqlalchemy.ext.asyncio import AsyncSession


async def record_audit(
    session: AsyncSession,
    *,
    principal: Principal | None,
    action: str,
    resource_type: str,
    resource_id: str,
    decision: str,
    outcome: str,
    approval_id: uuid.UUID | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    span = trace.get_current_span()
    ctx = span.get_span_context()
    trace_id = format(ctx.trace_id, "032x") if ctx and ctx.is_valid else correlation_id_var.get()
    session.add(
        AuditEvent(
            tenant_id=principal.tenant_id if principal else None,
            actor_id=principal.actor_id if principal else None,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            policy_decision=decision[:160],
            approval_id=approval_id,
            outcome=outcome[:32],
            trace_id=trace_id,
            details=redact(details or {}),
        )
    )
