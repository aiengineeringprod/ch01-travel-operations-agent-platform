"""Trip use cases: create, read (tenant and owner scoped), list, select an option, timeline."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from app.core.audit import record_audit
from app.core.auth import Principal
from app.core.errors import AppError
from app.core.policy import get_policy_engine
from app.core.telemetry import POLICY_DENIALS
from app.db.models import AuditEvent, BookingOperation, OperationTransition, SupplierOffer, Trip, TripOption
from app.db.repositories import TenantRepository, get_active_policy
from app.domain.schemas import EvidenceItem, OptionOut, Timeline, TimelineEvent, TripBrief, TripDetail
from app.domain.states import TripStatus
from app.services.operations import operation_out, propose_operation
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


async def create_trip(session: AsyncSession, principal: Principal, request_text: str) -> Trip:
    trip = Trip(
        tenant_id=principal.tenant_id,
        owner_id=principal.actor_id,
        status=TripStatus.PLANNING.value,
        request_text=request_text,
        brief={},
    )
    session.add(trip)
    await session.flush()
    await record_audit(session, principal=principal, action="trip.create", resource_type="trip", resource_id=str(trip.id),
                       decision="allow:role-create", outcome="created")
    await session.commit()
    return trip


async def get_visible_trip(session: AsyncSession, principal: Principal, trip_id: uuid.UUID) -> Trip:
    trip = await TenantRepository(session, principal.tenant_id).get_trip(trip_id)
    decision = get_policy_engine().evaluate("trip.read", principal, {"tenant_id": trip.tenant_id, "owner_id": trip.owner_id} if trip else {"tenant_id": None})
    if trip is None or not decision.allowed:
        # Cross-tenant and non-owner requests are indistinguishable from missing trips.
        raise AppError(404, "Not Found", "trip-not-found", "Trip not found.")
    return trip


async def list_trips(session: AsyncSession, principal: Principal, limit: int, offset: int) -> tuple[list[Trip], int]:
    owner = principal.actor_id if principal.role == "traveler" else None
    return await TenantRepository(session, principal.tenant_id).list_trips(limit, offset, owner_id=owner)


async def build_trip_detail(session: AsyncSession, trip: Trip) -> TripDetail:
    repo = TenantRepository(session, trip.tenant_id)
    option_rows = await repo.list_options(trip.id)
    options: list[OptionOut] = []
    for o in option_rows:
        offer = await session.get(SupplierOffer, o.offer_id)
        if offer is None:
            continue
        options.append(
            OptionOut(
                id=o.id,
                kind=offer.kind,
                label=offer.label,
                supplier=offer.supplier,
                supplier_ref=offer.supplier_ref,
                price_minor=offer.price_minor,
                currency=offer.currency,
                observed_at=offer.observed_at,
                citation=offer.citation,
                confidence=o.confidence,
                uncertainty=o.uncertainty,
                policy_status=o.policy_status,
                policy_notes=list(o.policy_notes or []),
            )
        )
    ops, _ = await repo.list_operations(100, 0, trip_id=trip.id)
    operations = [await operation_out(session, op) for op in ops]
    stored = trip.brief or {}
    return TripDetail(
        id=trip.id,
        tenant_id=trip.tenant_id,
        owner_id=trip.owner_id,
        status=TripStatus(trip.status),
        brief=TripBrief(**stored.get("brief", {})),
        options=options,
        evidence=[EvidenceItem(**e) for e in stored.get("evidence", [])],
        operations=operations,
        created_at=trip.created_at,
        updated_at=trip.updated_at,
    )


async def build_timeline(session: AsyncSession, trip: Trip) -> Timeline:
    events: list[TimelineEvent] = [
        TimelineEvent(at=trip.created_at, kind="trip.created", actor_id=trip.owner_id, message="Traveler request received and validated")
    ]
    ops = list((await session.scalars(select(BookingOperation).where(BookingOperation.trip_id == trip.id))).all())
    op_ids = [op.id for op in ops]
    if op_ids:
        transitions = await session.scalars(select(OperationTransition).where(OperationTransition.operation_id.in_(op_ids)))
        for t in transitions:
            events.append(TimelineEvent(at=t.at, kind="operation.transition", actor_id=t.actor_id,
                                        message=t.detail or f"moved to {t.to_state}", state=t.to_state))
    audits = await session.scalars(
        select(AuditEvent).where(AuditEvent.tenant_id == trip.tenant_id, AuditEvent.resource_id.in_([str(trip.id)] + [str(i) for i in op_ids]))
    )
    for a in audits:
        events.append(TimelineEvent(at=a.at, kind=a.action, actor_id=a.actor_id, message=f"{a.outcome} ({a.policy_decision})"))
    events.sort(key=lambda e: _aware(e.at))
    return Timeline(trip_id=trip.id, events=events)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


async def policy_for_tenant_kind(session: AsyncSession, tenant_kind: str) -> tuple[str, dict[str, Any] | None]:
    key = "corp-travel-policy" if tenant_kind == "corporate" else "traveler-default"
    rule = await get_active_policy(session, key)
    if rule is None:
        return key, None
    return f"{key}:v{rule.version}", rule.rule


async def select_option(
    session: AsyncSession,
    orchestrator: Any,
    principal: Principal,
    trip_id: uuid.UUID,
    option_id: uuid.UUID,
    idempotency_key: str | None,
) -> BookingOperation:
    trip = await get_visible_trip(session, principal, trip_id)
    decision = get_policy_engine().evaluate("option.select", principal, {"tenant_id": trip.tenant_id, "owner_id": trip.owner_id})
    if not decision.allowed:
        POLICY_DENIALS.labels("option.select").inc()
        await record_audit(session, principal=principal, action="option.select", resource_type="trip", resource_id=str(trip.id),
                           decision=f"deny:{decision.rule_ids[0]}", outcome="denied")
        await session.commit()
        raise AppError(403, "Forbidden", "policy-denied", decision.reason)

    option = await TenantRepository(session, trip.tenant_id).get_option(option_id)
    if option is None or option.trip_id != trip.id:
        raise AppError(404, "Not Found", "option-not-found", "Option not found on this trip.")
    key = idempotency_key or f"select:{trip.id}:{option.id}"
    repo = TenantRepository(session, trip.tenant_id)
    replay = await repo.get_operation_by_key(key)
    if replay is not None:
        if replay.option_id == option.id and replay.trip_id == trip.id:
            return replay  # duplicate delivery: return the original operation
        raise AppError(409, "Conflict", "idempotency-key-reused", "This Idempotency-Key was used for a different request.")
    if option.policy_status == "violation":
        POLICY_DENIALS.labels("policy.violation").inc()
        await record_audit(session, principal=principal, action="option.select", resource_type="trip", resource_id=str(trip.id),
                           decision="deny:policy-violation", outcome="denied")
        await session.commit()
        raise AppError(403, "Forbidden", "policy-violation", "This option violates the active policy and cannot be booked.")
    if trip.status != TripStatus.AWAITING_SELECTION.value:
        raise AppError(409, "Conflict", "invalid-state", f"Trip is {trip.status}; options can be selected only when awaiting selection.")

    await orchestrator.resume_selection(principal, trip.id, option.id, key)
    op = await repo.get_operation_by_key(key)
    if op is None:
        raise AppError(409, "Conflict", "selection-not-recorded", "The selection could not be recorded.")
    return op


async def propose_for_option(session: AsyncSession, principal: Principal, trip: Trip, option: TripOption, key: str) -> BookingOperation:
    offer = await session.get(SupplierOffer, option.offer_id)
    return await propose_operation(session, principal, trip, option, offer, idempotency_key=key)
