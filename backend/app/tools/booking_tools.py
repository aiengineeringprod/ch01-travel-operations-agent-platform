"""Approval-gated mutation tools. Each requires an approval bound to the exact operation.

External callers (MCP clients) must present ``approval_token``. The orchestrator, acting as
the trusted worker, may present ``approval_id`` for an approval already recorded against the
operation. The execution service re-verifies action, parameters hash, amount, expiry and
single use in every case.
"""

from __future__ import annotations

import uuid
from typing import Literal

from app.services.context import RunContext
from app.services.operations import execute_booking, execute_cancel
from app.tools.registry import ToolSpec, register
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession


class BookOfferIn(BaseModel):
    operation_id: uuid.UUID
    approval_token: str | None = Field(default=None, min_length=16, max_length=256)
    approval_id: uuid.UUID | None = None
    payment_token: str | None = Field(default=None, max_length=64, description="Tokenized sandbox reference only")


class CancelBookingIn(BaseModel):
    operation_id: uuid.UUID
    approval_token: str | None = Field(default=None, min_length=16, max_length=256)
    approval_id: uuid.UUID | None = None


class MutationResultOut(BaseModel):
    operation_id: uuid.UUID
    state: Literal["succeeded", "failed", "unknown_outcome"]
    reference: str | None = None
    failure_reason: str | None = None


async def _book(ctx: RunContext, session: AsyncSession, args: BookOfferIn) -> MutationResultOut:
    outcome = await execute_booking(
        session,
        ctx,
        args.operation_id,
        approval_token=args.approval_token,
        approval_id=args.approval_id,
        payment_token=args.payment_token,
    )
    return MutationResultOut(operation_id=args.operation_id, state=outcome.state, reference=outcome.reference, failure_reason=outcome.failure_reason)


async def _cancel(ctx: RunContext, session: AsyncSession, args: CancelBookingIn) -> MutationResultOut:
    outcome = await execute_cancel(session, ctx, args.operation_id, approval_token=args.approval_token, approval_id=args.approval_id)
    return MutationResultOut(operation_id=args.operation_id, state=outcome.state, reference=outcome.reference, failure_reason=outcome.failure_reason)


register(
    ToolSpec(
        name="book_offer",
        description="Book a selected offer in the sandbox. Requires a single-use approval bound to the operation.",
        input_model=BookOfferIn,
        output_model=MutationResultOut,
        scopes=frozenset({"bookings:write"}),
        side_effect="mutation",
        timeout_seconds=10.0,
        idempotent=True,
        requires_approval=True,
        handler=_book,
    )
)
register(
    ToolSpec(
        name="cancel_booking",
        description="Cancel a confirmed sandbox booking. Requires a single-use approval bound to the cancellation operation.",
        input_model=CancelBookingIn,
        output_model=MutationResultOut,
        scopes=frozenset({"bookings:write"}),
        side_effect="mutation",
        timeout_seconds=10.0,
        idempotent=True,
        requires_approval=True,
        handler=_cancel,
    )
)
