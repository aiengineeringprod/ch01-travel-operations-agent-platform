"""Booking operations: proposal, approval, approval-gated execution, reconciliation and cancellation.

State changes go through the explicit state machine. Timeouts become UNKNOWN_OUTCOME and are
resolved only by reconciliation against the supplier ledger; they are never retried blindly.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from app.core.audit import record_audit
from app.core.auth import Principal
from app.core.errors import AppError
from app.core.policy import get_policy_engine
from app.core.telemetry import APPROVALS, POLICY_DENIALS, UNKNOWN_OUTCOMES
from app.db.models import (
    BookingOperation,
    OperationTransition,
    SupplierConfirmation,
    SupplierOffer,
    Trip,
    TripOption,
    TripSegment,
)
from app.db.repositories import TenantRepository
from app.domain.schemas import ApprovalOut, OperationOut, SupplierConfirmationOut
from app.domain.states import OperationState, assert_transition
from app.services import approvals as approval_service
from app.services.context import RunContext
from app.tools.sandbox_adapters import PaymentDataRefused, SupplierRejected, SupplierTimeout, adapter_for
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass
class Outcome:
    state: str
    reference: str | None = None
    failure_reason: str | None = None


def params_hash(payload: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


async def transition(session: AsyncSession, op: BookingOperation, target: OperationState, actor_id: uuid.UUID | None, detail: str = "") -> None:
    new_state = assert_transition(op.state, target)
    session.add(
        OperationTransition(operation_id=op.id, from_state=op.state, to_state=new_state.value, actor_id=actor_id, at=datetime.now(UTC), detail=detail[:500])
    )
    op.state = new_state.value
    op.version += 1
    if new_state is OperationState.UNKNOWN_OUTCOME:
        UNKNOWN_OUTCOMES.inc()
    await session.flush()


async def propose_operation(
    session: AsyncSession,
    principal: Principal,
    trip: Trip,
    option: TripOption,
    offer: SupplierOffer,
    *,
    idempotency_key: str,
    op_type: str = "book",
) -> BookingOperation:
    repo = TenantRepository(session, principal.tenant_id)
    existing = await repo.get_operation_by_key(idempotency_key)
    if existing is not None:
        if existing.trip_id == trip.id and existing.option_id == option.id:
            return existing  # duplicate command: same logical booking
        raise AppError(409, "Conflict", "idempotency-key-reused", "This Idempotency-Key was used for a different request.")
    payload = {
        "type": op_type,
        "trip_id": str(trip.id),
        "option_id": str(option.id),
        "offer_key": offer.offer_key,
        "supplier_ref": offer.supplier_ref,
        "amount_minor": offer.price_minor,
        "currency": offer.currency,
    }
    op = BookingOperation(
        tenant_id=trip.tenant_id,
        trip_id=trip.id,
        type=op_type,
        option_id=option.id,
        state=OperationState.PROPOSED.value,
        amount_minor=offer.price_minor,
        currency=offer.currency,
        idempotency_key=idempotency_key,
        requester_id=principal.actor_id,
        params=payload,
        params_hash=params_hash(payload),
    )
    session.add(op)
    await session.flush()
    session.add(OperationTransition(operation_id=op.id, from_state=None, to_state="proposed", actor_id=principal.actor_id, detail="proposed"))
    await record_audit(session, principal=principal, action="operation.propose", resource_type="operation", resource_id=str(op.id),
                       decision="allow:trip-owner", outcome="proposed", details={"type": op_type, "amount_minor": op.amount_minor})
    await session.flush()
    return op


async def approve_operation(session: AsyncSession, settings, principal: Principal, op: BookingOperation, trip: Trip) -> tuple[Any, str]:
    decision = get_policy_engine().evaluate(
        "operation.approve",
        principal,
        {"tenant_id": op.tenant_id, "owner_id": trip.owner_id, "requester_id": op.requester_id, "operation_type": op.type},
    )
    if not decision.allowed:
        POLICY_DENIALS.labels("operation.approve").inc()
        await record_audit(session, principal=principal, action="operation.approve", resource_type="operation", resource_id=str(op.id),
                           decision=f"deny:{decision.rule_ids[0]}", outcome="denied")
        await session.commit()
        raise AppError(403, "Forbidden", "policy-denied", decision.reason)
    if op.state != OperationState.PROPOSED.value:
        raise AppError(409, "Conflict", "invalid-state", f"Only proposed operations can be approved (state is {op.state}).")
    approval, token = await approval_service.create_approval(session, settings, principal, op, target_ref=op.params.get("offer_key", ""))
    await transition(session, op, OperationState.APPROVED, principal.actor_id, detail="approved by human; single-use token issued")
    APPROVALS.labels("approved").inc()
    await record_audit(session, principal=principal, action="operation.approve", resource_type="operation", resource_id=str(op.id),
                       decision=f"allow:{decision.rule_ids[0]}", outcome="approved", approval_id=approval.id)
    await session.commit()
    return approval, token


async def _offer_for(session: AsyncSession, option: TripOption) -> SupplierOffer:
    offer = await session.get(SupplierOffer, option.offer_id)
    if offer is None:
        raise AppError(409, "Conflict", "offer-missing", "The option's supplier snapshot is missing.")
    return offer


async def _record_segment(session: AsyncSession, op: BookingOperation, offer: SupplierOffer, reference: str) -> None:
    session.add(SupplierConfirmation(operation_id=op.id, reference=reference, supplier=offer.supplier))
    session.add(
        TripSegment(tenant_id=op.tenant_id, trip_id=op.trip_id, operation_id=op.id, kind=offer.kind, supplier=offer.supplier,
                    supplier_ref=offer.supplier_ref, location=offer.location, status="booked")
    )
    trip = await session.get(Trip, op.trip_id)
    if trip is not None:
        trip.status = "booked"


async def execute_booking(
    session: AsyncSession,
    ctx: RunContext,
    operation_id: uuid.UUID,
    *,
    approval_token: str | None = None,
    approval_id: uuid.UUID | None = None,
    payment_token: str | None = None,
) -> Outcome:
    principal = ctx.principal
    repo = TenantRepository(session, principal.tenant_id)
    op = await repo.get_operation(operation_id)
    if op is None:
        raise AppError(404, "Not Found", "operation-not-found", "Operation not found.")
    if op.type not in {"book", "rebook"}:
        raise AppError(409, "Conflict", "wrong-operation-type", "Only book and rebook operations execute here.")
    try:
        adapter = adapter_for((await _offer_for(session, await _option(repo, op))).kind)
        adapter.validate_payment(payment_token)
    except PaymentDataRefused as exc:
        raise AppError(422, "Unprocessable Entity", "payment-data-refused", str(exc)) from exc

    if approval_token:
        await approval_service.consume_token(session, token=approval_token, op=op, action=op.type)
    elif approval_id and ctx.internal_worker:
        await approval_service.consume_internal(session, approval_id=approval_id, op=op, action=op.type)
    else:
        raise AppError(403, "Forbidden", "approval-required", "Execution requires an approval bound to this operation.")

    decision = get_policy_engine().evaluate("booking.execute", principal, {"tenant_id": op.tenant_id, "approval_verified": True})
    if not decision.allowed:
        raise AppError(403, "Forbidden", "policy-denied", decision.reason)
    await transition(session, op, OperationState.EXECUTING, principal.actor_id, detail="sandbox booking started")
    await session.commit()

    offer = await _offer_for(session, await _option(repo, op))
    try:
        reference = await asyncio.wait_for(
            adapter.book(
                session,
                idempotency_key=op.idempotency_key,
                supplier=offer.supplier,
                supplier_ref=offer.supplier_ref,
                amount_minor=op.amount_minor,
                currency=op.currency,
                payment_token=payment_token,
            ),
            timeout=ctx.settings.supplier_timeout_seconds,
        )
    except (SupplierTimeout, TimeoutError):
        await transition(session, op, OperationState.UNKNOWN_OUTCOME, principal.actor_id, detail="supplier timeout; reconciliation required")
        await record_audit(session, principal=principal, action="operation.execute", resource_type="operation", resource_id=str(op.id),
                           decision="allow:approval-bound", outcome="unknown_outcome", approval_id=approval_id)
        await session.commit()
        return Outcome("unknown_outcome", None, "Supplier timeout: outcome unknown, reconciliation required")
    except SupplierRejected as exc:
        await transition(session, op, OperationState.FAILED, principal.actor_id, detail=str(exc))
        op.failure_reason = str(exc)[:500]
        await record_audit(session, principal=principal, action="operation.execute", resource_type="operation", resource_id=str(op.id),
                           decision="allow:approval-bound", outcome="failed")
        await session.commit()
        return Outcome("failed", None, str(exc))

    await _record_segment(session, op, offer, reference)
    await transition(session, op, OperationState.SUCCEEDED, principal.actor_id, detail=f"supplier confirmed {reference}")
    await record_audit(session, principal=principal, action="operation.execute", resource_type="operation", resource_id=str(op.id),
                       decision="allow:approval-bound", outcome="succeeded")
    await session.commit()
    return Outcome("succeeded", reference, None)


async def _option(repo: TenantRepository, op: BookingOperation) -> TripOption:
    option = await repo.get_option(op.option_id) if op.option_id else None
    if option is None:
        raise AppError(409, "Conflict", "option-missing", "The operation has no option.")
    return option


async def reconcile_operation(session: AsyncSession, principal: Principal, op: BookingOperation, trip: Trip) -> BookingOperation:
    decision = get_policy_engine().evaluate(
        "operation.reconcile", principal, {"tenant_id": op.tenant_id, "owner_id": trip.owner_id, "requester_id": op.requester_id}
    )
    if not decision.allowed:
        raise AppError(403, "Forbidden", "policy-denied", decision.reason)
    if op.state != OperationState.UNKNOWN_OUTCOME.value:
        raise AppError(409, "Conflict", "invalid-state", "Only unknown-outcome operations can be reconciled.")
    option = await TenantRepository(session, op.tenant_id).get_option(op.option_id)
    offer = await _offer_for(session, option)
    row = await adapter_for(offer.kind).lookup(session, op.idempotency_key)
    if row is not None:
        await _record_segment(session, op, offer, row.reference)
        await transition(session, op, OperationState.SUCCEEDED, principal.actor_id, detail=f"reconciled: supplier ledger holds {row.reference}")
    else:
        await transition(session, op, OperationState.FAILED, principal.actor_id, detail="reconciled: supplier has no record of this request")
        op.failure_reason = "Reconciliation found no supplier record"
    await record_audit(session, principal=principal, action="operation.reconcile", resource_type="operation", resource_id=str(op.id),
                       decision=f"allow:{decision.rule_ids[0]}", outcome=op.state)
    await session.commit()
    return op


async def request_cancellation(session: AsyncSession, principal: Principal, original: BookingOperation, trip: Trip) -> BookingOperation:
    decision = get_policy_engine().evaluate(
        "operation.cancel_request", principal, {"tenant_id": original.tenant_id, "owner_id": trip.owner_id}
    )
    if not decision.allowed:
        POLICY_DENIALS.labels("operation.cancel_request").inc()
        raise AppError(403, "Forbidden", "policy-denied", decision.reason)
    if original.state != OperationState.SUCCEEDED.value or original.type != "book":
        raise AppError(409, "Conflict", "invalid-state", "Only succeeded bookings can be cancelled.")
    option_offer = await _offer_for(session, await TenantRepository(session, original.tenant_id).get_option(original.option_id))
    op = BookingOperation(
        tenant_id=original.tenant_id,
        trip_id=trip.id,
        type="cancel",
        option_id=original.option_id,
        state=OperationState.PROPOSED.value,
        amount_minor=original.amount_minor,
        currency=original.currency,
        idempotency_key=f"cancel:{original.id}",
        requester_id=principal.actor_id,
        params={"type": "cancel", "original_operation_id": str(original.id), "offer_key": option_offer.offer_key, "amount_minor": original.amount_minor},
        params_hash="",
    )
    op.params_hash = params_hash(op.params)
    session.add(op)
    await session.flush()
    session.add(OperationTransition(operation_id=op.id, from_state=None, to_state="proposed", actor_id=principal.actor_id, detail="cancellation proposed"))
    await record_audit(session, principal=principal, action="operation.cancel_request", resource_type="operation", resource_id=str(op.id),
                       decision=f"allow:{decision.rule_ids[0]}", outcome="proposed")
    await session.commit()
    return op


async def execute_cancel(session: AsyncSession, ctx: RunContext, operation_id: uuid.UUID, *, approval_token: str | None = None, approval_id: uuid.UUID | None = None) -> Outcome:
    principal = ctx.principal
    op = await TenantRepository(session, principal.tenant_id).get_operation(operation_id)
    if op is None:
        raise AppError(404, "Not Found", "operation-not-found", "Operation not found.")
    if op.type != "cancel":
        raise AppError(409, "Conflict", "wrong-operation-type", "Only cancel operations execute here.")
    if approval_token:
        await approval_service.consume_token(session, token=approval_token, op=op, action="cancel")
    elif approval_id and ctx.internal_worker:
        await approval_service.consume_internal(session, approval_id=approval_id, op=op, action="cancel")
    else:
        raise AppError(403, "Forbidden", "approval-required", "Cancellation requires an approval bound to this operation.")
    await transition(session, op, OperationState.EXECUTING, principal.actor_id, detail="sandbox cancellation started")
    original = await TenantRepository(session, principal.tenant_id).get_operation(uuid.UUID(op.params["original_operation_id"]))
    confirmation = await TenantRepository(session, principal.tenant_id).get_confirmation(original.id) if original else None
    option = await TenantRepository(session, principal.tenant_id).get_option(op.option_id)
    offer = await _offer_for(session, option)
    cancelled = bool(confirmation) and await adapter_for(offer.kind).cancel(session, reference=confirmation.reference)
    if cancelled:
        await transition(session, op, OperationState.SUCCEEDED, principal.actor_id, detail=f"supplier cancelled {confirmation.reference}")
        for seg in await TenantRepository(session, principal.tenant_id).list_segments(op.trip_id):
            if seg.operation_id == original.id:
                seg.status = "cancelled"
        trip = await session.get(Trip, op.trip_id)
        if trip is not None:
            trip.status = "cancelled"
        result = Outcome("succeeded", confirmation.reference)
    else:
        await transition(session, op, OperationState.FAILED, principal.actor_id, detail="supplier could not find the booking to cancel")
        result = Outcome("failed", None, "Supplier could not find the booking to cancel")
    await record_audit(session, principal=principal, action="operation.execute", resource_type="operation", resource_id=str(op.id),
                       decision="allow:approval-bound", outcome=result.state)
    await session.commit()
    return result


REFUND_FEATURE_DISABLED = AppError(404, "Not Found", "feature-not-enabled", "Refund execution is not enabled in this deployment.")


def _require_refunds(settings) -> None:
    if not settings.features.on("REFUND_EXECUTION"):
        raise REFUND_FEATURE_DISABLED


async def propose_refund(session: AsyncSession, settings, principal: Principal, original: BookingOperation, trip: Trip) -> BookingOperation:
    """Propose a full refund of a succeeded booking (sandbox). Supervisor approval is required by policy."""
    _require_refunds(settings)
    decision = get_policy_engine().evaluate(
        "operation.cancel_request", principal, {"tenant_id": original.tenant_id, "owner_id": trip.owner_id}
    )
    if not decision.allowed:
        POLICY_DENIALS.labels("operation.cancel_request").inc()
        raise AppError(403, "Forbidden", "policy-denied", decision.reason)
    if original.state != OperationState.SUCCEEDED.value or original.type != "book":
        raise AppError(409, "Conflict", "invalid-state", "Only succeeded bookings can be refunded.")
    repo = TenantRepository(session, original.tenant_id)
    key = f"refund:{original.id}"
    existing = await repo.get_operation_by_key(key)
    if existing is not None:
        return existing  # duplicate command: the same refund request
    option_offer = await _offer_for(session, await repo.get_option(original.option_id))
    payload = {
        "type": "refund",
        "original_operation_id": str(original.id),
        "offer_key": option_offer.offer_key,
        "amount_minor": original.amount_minor,
        "currency": original.currency,
    }
    op = BookingOperation(
        tenant_id=original.tenant_id,
        trip_id=trip.id,
        type="refund",
        option_id=original.option_id,
        state=OperationState.PROPOSED.value,
        amount_minor=original.amount_minor,
        currency=original.currency,
        idempotency_key=key,
        requester_id=principal.actor_id,
        params=payload,
        params_hash=params_hash(payload),
    )
    session.add(op)
    await session.flush()
    session.add(OperationTransition(operation_id=op.id, from_state=None, to_state="proposed", actor_id=principal.actor_id, detail="refund proposed"))
    await record_audit(session, principal=principal, action="operation.refund_request", resource_type="operation", resource_id=str(op.id),
                       decision=f"allow:{decision.rule_ids[0]}", outcome="proposed", details={"amount_minor": op.amount_minor})
    await session.commit()
    return op


async def execute_refund(
    session: AsyncSession,
    ctx: RunContext,
    operation_id: uuid.UUID,
    *,
    approval_token: str | None = None,
    approval_id: uuid.UUID | None = None,
) -> Outcome:
    """Execute an approved refund against the sandbox ledger. Single-use approval, bound to the exact refund."""
    _require_refunds(ctx.settings)
    principal = ctx.principal
    repo = TenantRepository(session, principal.tenant_id)
    op = await repo.get_operation(operation_id)
    if op is None:
        raise AppError(404, "Not Found", "operation-not-found", "Operation not found.")
    if op.type != "refund":
        raise AppError(409, "Conflict", "wrong-operation-type", "Only refund operations execute here.")
    if approval_token:
        await approval_service.consume_token(session, token=approval_token, op=op, action="refund")
    elif approval_id and ctx.internal_worker:
        await approval_service.consume_internal(session, approval_id=approval_id, op=op, action="refund")
    else:
        raise AppError(403, "Forbidden", "approval-required", "Refund requires an approval bound to this operation.")
    await transition(session, op, OperationState.EXECUTING, principal.actor_id, detail="sandbox refund started")
    original = await repo.get_operation(uuid.UUID(op.params["original_operation_id"]))
    confirmation = await repo.get_confirmation(original.id) if original else None
    adapter = adapter_for((await _offer_for(session, await repo.get_option(op.option_id))).kind)
    refund_reference = await adapter.refund(session, reference=confirmation.reference, refund_key=op.idempotency_key) if confirmation else None
    if refund_reference:
        await transition(session, op, OperationState.SUCCEEDED, principal.actor_id, detail=f"sandbox refund {refund_reference}")
        for seg in await repo.list_segments(op.trip_id):
            if seg.operation_id == original.id:
                seg.status = "refunded"
        result = Outcome("succeeded", refund_reference)
    else:
        await transition(session, op, OperationState.FAILED, principal.actor_id, detail="sandbox has no confirmed booking to refund")
        op.failure_reason = "Sandbox has no confirmed booking to refund"
        result = Outcome("failed", None, op.failure_reason)
    await record_audit(session, principal=principal, action="operation.execute", resource_type="operation", resource_id=str(op.id),
                       decision="allow:approval-bound", outcome=result.state)
    await session.commit()
    return result


def to_operation_out(op: BookingOperation, confirmation: SupplierConfirmation | None, approval: Any | None) -> OperationOut:
    return OperationOut(
        id=op.id,
        trip_id=op.trip_id,
        type=op.type,
        option_id=op.option_id,
        state=OperationState(op.state),
        amount_minor=op.amount_minor,
        currency=op.currency,
        idempotency_key=op.idempotency_key,
        supplier_confirmation=SupplierConfirmationOut(reference=confirmation.reference, confirmed_at=confirmation.confirmed_at) if confirmation else None,
        approval=ApprovalOut(id=approval.id, approver_id=approval.approver_id, expires_at=approval.expires_at, consumed_at=approval.consumed_at) if approval else None,
        failure_reason=op.failure_reason,
        created_at=op.created_at,
        updated_at=op.updated_at,
    )


async def operation_out(session: AsyncSession, op: BookingOperation) -> OperationOut:
    repo = TenantRepository(session, op.tenant_id)
    return to_operation_out(op, await repo.get_confirmation(op.id), await repo.get_approval_for_operation(op.id))
