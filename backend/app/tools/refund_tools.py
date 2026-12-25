"""Approval-gated refund tool (sandbox only). Requires FEATURE_REFUND_EXECUTION=on and a supervisor's approval."""

from __future__ import annotations

import uuid

from app.services.context import RunContext
from app.services.operations import execute_refund
from app.tools.registry import ToolSpec, register
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession


class RefundBookingIn(BaseModel):
    operation_id: uuid.UUID
    approval_token: str | None = Field(default=None, min_length=16, max_length=256)
    approval_id: uuid.UUID | None = None


class RefundResultOut(BaseModel):
    operation_id: uuid.UUID
    state: str
    reference: str | None = None
    failure_reason: str | None = None


async def _refund(ctx: RunContext, session: AsyncSession, args: RefundBookingIn) -> RefundResultOut:
    outcome = await execute_refund(session, ctx, args.operation_id, approval_token=args.approval_token, approval_id=args.approval_id)
    return RefundResultOut(operation_id=args.operation_id, state=outcome.state, reference=outcome.reference, failure_reason=outcome.failure_reason)


register(
    ToolSpec(
        name="refund_booking",
        description="Refund a succeeded sandbox booking. Requires FEATURE_REFUND_EXECUTION and a single-use supervisor approval bound to the refund operation.",
        input_model=RefundBookingIn,
        output_model=RefundResultOut,
        scopes=frozenset({"bookings:write"}),
        side_effect="mutation",
        timeout_seconds=10.0,
        idempotent=True,
        requires_approval=True,
        handler=_refund,
    )
)
