"""Tenant-scoped repositories. Every query carries ``tenant_id``; a foreign id returns None (404 upstream)."""

from __future__ import annotations

import uuid

from app.db.models import (
    Approval,
    AuditEvent,
    BookingOperation,
    DisruptionEvent,
    IngestionRun,
    OperationTransition,
    PolicyRule,
    SupplierConfirmation,
    SupplierOffer,
    Trip,
    TripOption,
    TripSegment,
)
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession


class TenantRepository:
    def __init__(self, session: AsyncSession, tenant_id: uuid.UUID):
        self.session = session
        self.tenant_id = tenant_id
        # Recorded on the session so FEATURE_RLS can bind app.tenant_id to every transaction (see app/db/rls.py).
        session.info["tenant_id"] = tenant_id

    # trips ------------------------------------------------------------
    async def get_trip(self, trip_id: uuid.UUID) -> Trip | None:
        return await self.session.scalar(select(Trip).where(Trip.id == trip_id, Trip.tenant_id == self.tenant_id))

    async def list_trips(self, limit: int, offset: int, owner_id: uuid.UUID | None = None) -> tuple[list[Trip], int]:
        q = select(Trip).where(Trip.tenant_id == self.tenant_id)
        if owner_id is not None:
            q = q.where(Trip.owner_id == owner_id)
        total = await self.session.scalar(select(func.count()).select_from(q.subquery())) or 0
        rows = await self.session.scalars(q.order_by(Trip.created_at.desc()).limit(limit).offset(offset))
        return list(rows), int(total)

    async def list_options(self, trip_id: uuid.UUID) -> list[TripOption]:
        rows = await self.session.scalars(
            select(TripOption).where(TripOption.trip_id == trip_id, TripOption.tenant_id == self.tenant_id).order_by(TripOption.created_at)
        )
        return list(rows)

    async def get_option(self, option_id: uuid.UUID) -> TripOption | None:
        return await self.session.scalar(select(TripOption).where(TripOption.id == option_id, TripOption.tenant_id == self.tenant_id))

    async def list_segments(self, trip_id: uuid.UUID) -> list[TripSegment]:
        rows = await self.session.scalars(
            select(TripSegment).where(TripSegment.trip_id == trip_id, TripSegment.tenant_id == self.tenant_id).order_by(TripSegment.created_at)
        )
        return list(rows)

    # operations -------------------------------------------------------
    async def get_operation(self, op_id: uuid.UUID) -> BookingOperation | None:
        return await self.session.scalar(
            select(BookingOperation).where(BookingOperation.id == op_id, BookingOperation.tenant_id == self.tenant_id)
        )

    async def get_operation_by_key(self, key: str) -> BookingOperation | None:
        return await self.session.scalar(
            select(BookingOperation).where(BookingOperation.idempotency_key == key, BookingOperation.tenant_id == self.tenant_id)
        )

    async def list_operations(self, limit: int, offset: int, trip_id: uuid.UUID | None = None) -> tuple[list[BookingOperation], int]:
        q = select(BookingOperation).where(BookingOperation.tenant_id == self.tenant_id)
        if trip_id is not None:
            q = q.where(BookingOperation.trip_id == trip_id)
        total = await self.session.scalar(select(func.count()).select_from(q.subquery())) or 0
        rows = await self.session.scalars(q.order_by(BookingOperation.created_at.desc()).limit(limit).offset(offset))
        return list(rows), int(total)

    async def list_transitions(self, op_id: uuid.UUID) -> list[OperationTransition]:
        rows = await self.session.scalars(
            select(OperationTransition).where(OperationTransition.operation_id == op_id).order_by(OperationTransition.at)
        )
        return list(rows)

    async def get_confirmation(self, op_id: uuid.UUID) -> SupplierConfirmation | None:
        return await self.session.scalar(select(SupplierConfirmation).where(SupplierConfirmation.operation_id == op_id))

    async def get_approval_for_operation(self, op_id: uuid.UUID) -> Approval | None:
        return await self.session.scalar(select(Approval).where(Approval.operation_id == op_id, Approval.tenant_id == self.tenant_id))

    async def list_approvals(self, limit: int, offset: int) -> tuple[list[Approval], int]:
        q = select(Approval).where(Approval.tenant_id == self.tenant_id)
        total = await self.session.scalar(select(func.count()).select_from(q.subquery())) or 0
        rows = await self.session.scalars(q.order_by(Approval.created_at.desc()).limit(limit).offset(offset))
        return list(rows), int(total)

    async def count_operations_by_state(self) -> dict[str, int]:
        rows = await self.session.execute(
            select(BookingOperation.state, func.count()).where(BookingOperation.tenant_id == self.tenant_id).group_by(BookingOperation.state)
        )
        return {state: int(n) for state, n in rows.all()}

    async def list_audit(self, limit: int, offset: int) -> tuple[list[AuditEvent], int]:
        q = select(AuditEvent).where(AuditEvent.tenant_id == self.tenant_id)
        total = await self.session.scalar(select(func.count()).select_from(q.subquery())) or 0
        rows = await self.session.scalars(q.order_by(AuditEvent.at.desc()).limit(limit).offset(offset))
        return list(rows), int(total)

    async def count_audit(self, action: str, decision_prefix: str | None = None) -> int:
        q = select(func.count()).select_from(AuditEvent).where(AuditEvent.tenant_id == self.tenant_id, AuditEvent.action == action)
        if decision_prefix:
            q = q.where(AuditEvent.policy_decision.startswith(decision_prefix))
        return int(await self.session.scalar(q) or 0)

    async def count_denials(self) -> int:
        return int(await self.session.scalar(select(func.count()).select_from(AuditEvent).where(AuditEvent.tenant_id == self.tenant_id, AuditEvent.outcome == "denied")) or 0)

    async def count_trips(self) -> int:
        return int(await self.session.scalar(select(func.count()).select_from(Trip).where(Trip.tenant_id == self.tenant_id)) or 0)


# Shared catalogue, policy and ingestion tables are not tenant-owned.
async def get_offer_by_key(session: AsyncSession, key: str) -> SupplierOffer | None:
    return await session.scalar(select(SupplierOffer).where(SupplierOffer.offer_key == key))


async def list_offers_for(session: AsyncSession, location: str, kind: str | None = None) -> list[SupplierOffer]:
    q = select(SupplierOffer).where(func.lower(SupplierOffer.location) == location.lower())
    if kind:
        q = q.where(SupplierOffer.kind == kind)
    return list(await session.scalars(q.order_by(SupplierOffer.price_minor)))


async def get_active_policy(session: AsyncSession, key: str) -> PolicyRule | None:
    return await session.scalar(select(PolicyRule).where(PolicyRule.key == key).order_by(PolicyRule.version.desc()).limit(1))


async def get_event_by_external_id(session: AsyncSession, external_id: str) -> DisruptionEvent | None:
    return await session.scalar(select(DisruptionEvent).where(DisruptionEvent.external_event_id == external_id))


async def get_event(session: AsyncSession, event_id: uuid.UUID) -> DisruptionEvent | None:
    return await session.get(DisruptionEvent, event_id)


async def list_events(session: AsyncSession, limit: int, offset: int) -> tuple[list[DisruptionEvent], int]:
    total = await session.scalar(select(func.count()).select_from(DisruptionEvent)) or 0
    rows = await session.scalars(select(DisruptionEvent).order_by(DisruptionEvent.ingested_at.desc()).limit(limit).offset(offset))
    return list(rows), int(total)


async def list_runs(session: AsyncSession, limit: int, offset: int) -> tuple[list[IngestionRun], int]:
    total = await session.scalar(select(func.count()).select_from(IngestionRun)) or 0
    rows = await session.scalars(select(IngestionRun).order_by(IngestionRun.started_at.desc()).limit(limit).offset(offset))
    return list(rows), int(total)
