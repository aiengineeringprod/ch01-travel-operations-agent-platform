"""Approval service: single-use, expiring approval tokens bound to the exact operation.

Only a SHA-256 hash of the token is stored. Consumption is an atomic conditional UPDATE so
two concurrent executions cannot both succeed.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from app.core.auth import Principal
from app.core.config import Settings
from app.core.errors import AppError
from app.db.models import Approval, BookingOperation
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def create_approval(
    session: AsyncSession, settings: Settings, principal: Principal, op: BookingOperation, target_ref: str
) -> tuple[Approval, str]:
    existing = await session.scalar(select(Approval).where(Approval.operation_id == op.id))
    if existing is not None:
        raise AppError(409, "Conflict", "approval-exists", "This operation already has an approval; approvals are single use.")
    token = secrets.token_urlsafe(32)
    approval = Approval(
        tenant_id=op.tenant_id,
        operation_id=op.id,
        requester_id=op.requester_id,
        approver_id=principal.actor_id,
        action=op.type,
        target_ref=target_ref[:120],
        params_hash=op.params_hash,
        amount_minor=op.amount_minor,
        currency=op.currency,
        token_hash=hash_token(token),
        expires_at=datetime.now(UTC) + timedelta(seconds=settings.approval_ttl_seconds),
    )
    session.add(approval)
    await session.flush()
    return approval, token


def _check_binding(approval: Approval, op: BookingOperation, action: str) -> None:
    if approval.operation_id != op.id:
        raise AppError(403, "Forbidden", "approval-mismatch", "Approval is bound to a different operation.")
    if approval.action != action or approval.params_hash != op.params_hash or approval.amount_minor != op.amount_minor:
        raise AppError(403, "Forbidden", "approval-params-changed", "Approval no longer matches the exact action and parameters.")
    if approval.expires_at <= datetime.now(UTC):
        raise AppError(403, "Forbidden", "approval-expired", "The approval has expired; request a new one.")


async def _consume(session: AsyncSession, approval: Approval) -> None:
    result = await session.execute(
        update(Approval)
        .where(Approval.id == approval.id, Approval.consumed_at.is_(None))
        .values(consumed_at=datetime.now(UTC))
    )
    if result.rowcount != 1:
        raise AppError(409, "Conflict", "approval-consumed", "This approval was already used and cannot be reused.")
    await session.refresh(approval)


async def consume_token(session: AsyncSession, *, token: str, op: BookingOperation, action: str) -> Approval:
    approval = await session.scalar(select(Approval).where(Approval.token_hash == hash_token(token)))
    if approval is None:
        raise AppError(403, "Forbidden", "approval-invalid", "The approval token is not recognised.")
    _check_binding(approval, op, action)
    await _consume(session, approval)
    return approval


async def consume_internal(session: AsyncSession, *, approval_id: uuid.UUID, op: BookingOperation, action: str) -> Approval:
    """Trusted worker path: the approval row must already exist for this operation."""
    approval = await session.get(Approval, approval_id)
    if approval is None:
        raise AppError(403, "Forbidden", "approval-invalid", "No approval exists for this id.")
    _check_binding(approval, op, action)
    await _consume(session, approval)
    return approval
