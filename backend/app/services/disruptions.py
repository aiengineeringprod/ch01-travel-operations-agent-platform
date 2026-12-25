"""Disruption workflow: ingest supplier/weather events idempotently, assess impact, propose alternatives."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from app.agents.disruption_agent import DisruptionAgent
from app.agents.policy_agent import PolicyAgent
from app.agents.rebooking_agent import RebookingAgent
from app.core.audit import record_audit
from app.core.auth import Principal
from app.core.errors import AppError
from app.core.policy import get_policy_engine
from app.db.models import DisruptionEvent, SupplierOffer, Trip, TripOption
from app.db.repositories import TenantRepository, get_event, get_event_by_external_id, list_offers_for
from app.domain.schemas import CandidateOption, DisruptionProposalOut, OptionOut, SupplierEventIn
from app.domain.states import TripStatus
from app.services.operations import operation_out, propose_operation
from app.services.trips import get_visible_trip, policy_for_tenant_kind
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


async def ingest_event(session: AsyncSession, principal: Principal, body: SupplierEventIn) -> tuple[DisruptionEvent, bool]:
    decision = get_policy_engine().evaluate("supplier_event.ingest", principal, {})
    if not decision.allowed:
        raise AppError(403, "Forbidden", "policy-denied", decision.reason)
    existing = await get_event_by_external_id(session, body.external_event_id)
    if existing is not None:
        # Duplicate delivery of the same supplier event: no second effect.
        return existing, False
    event = DisruptionEvent(
        external_event_id=body.external_event_id,
        kind=body.kind,
        supplier=body.supplier,
        affected_ref=body.affected_ref,
        severity=body.severity,
        location=body.location,
        event_time=body.event_time if body.event_time.tzinfo else body.event_time.replace(tzinfo=UTC),
        summary=body.summary,
        payload=body.payload,  # stored as untrusted data, never interpreted
        ingested_by=principal.actor_id,
    )
    session.add(event)
    await session.flush()
    await record_audit(session, principal=principal, action="supplier_event.ingest", resource_type="supplier_event",
                       resource_id=body.external_event_id, decision="allow:ops-ingest", outcome="ingested")
    await session.commit()
    return event, True


async def propose_disruption(session: AsyncSession, principal: Principal, trip_id: uuid.UUID, event_id: uuid.UUID) -> DisruptionProposalOut:
    trip: Trip = await get_visible_trip(session, principal, trip_id)
    decision = get_policy_engine().evaluate("disruption.propose", principal, {"tenant_id": trip.tenant_id, "owner_id": trip.owner_id})
    if not decision.allowed:
        raise AppError(403, "Forbidden", "policy-denied", decision.reason)
    event = await get_event(session, event_id)
    if event is None:
        raise AppError(404, "Not Found", "event-not-found", "Supplier event not found.")

    repo = TenantRepository(session, trip.tenant_id)
    segments = [
        {"supplier_ref": s.supplier_ref, "location": s.location, "kind": s.kind}
        for s in await repo.list_segments(trip.id)
    ]
    event_dict = {"affected_ref": event.affected_ref, "location": event.location, "kind": event.kind, "severity": event.severity}
    impact = DisruptionAgent().run(segments, event_dict)

    catalogue_rows: list[SupplierOffer] = []
    for location in sorted({s["location"] for s in segments}):
        catalogue_rows.extend(await list_offers_for(session, location))
    catalogue = [
        {
            "offer_key": o.offer_key, "kind": o.kind, "supplier": o.supplier, "supplier_ref": o.supplier_ref,
            "label": o.label, "location": o.location, "price_minor": o.price_minor, "currency": o.currency,
            "observed_at": o.observed_at, "citation": o.citation, "attributes": o.attributes,
        }
        for o in catalogue_rows
    ]
    now = datetime.now(UTC)
    candidates: list[CandidateOption] = RebookingAgent().run(impact, segments, catalogue, now)

    rule_id, rule = await policy_for_tenant_kind(session, principal.tenant_kind)
    findings = {f.offer_key: f for f in PolicyAgent().run(candidates, rule, rule_id, now)}

    alternatives: list[OptionOut] = []
    option_rows: list[TripOption] = []
    for c in candidates:
        offer = next(o for o in catalogue_rows if o.offer_key == c.offer_key)
        finding = findings[c.offer_key]
        option = await session.scalar(select(TripOption).where(TripOption.trip_id == trip.id, TripOption.offer_id == offer.id))
        if option is None:
            option = TripOption(
                tenant_id=trip.tenant_id, trip_id=trip.id, offer_id=offer.id, confidence=c.confidence,
                uncertainty=c.uncertainty, policy_status=finding.status, policy_notes=finding.notes,
            )
            session.add(option)
            await session.flush()
        else:
            option.confidence, option.uncertainty = c.confidence, c.uncertainty
            option.policy_status, option.policy_notes = finding.status, finding.notes
        option_rows.append(option)
        alternatives.append(
            OptionOut(id=option.id, kind=offer.kind, label=offer.label, supplier=offer.supplier, supplier_ref=offer.supplier_ref,
                      price_minor=offer.price_minor, currency=offer.currency, observed_at=offer.observed_at, citation=offer.citation,
                      confidence=c.confidence, uncertainty=c.uncertainty, policy_status=finding.status, policy_notes=finding.notes)
        )

    operation = None
    if option_rows and findings[candidates[0].offer_key].status != "violation":
        offer = next(o for o in catalogue_rows if o.offer_key == candidates[0].offer_key)
        op = await propose_operation(session, principal, trip, option_rows[0], offer,
                                     idempotency_key=f"rebook:{event.id}:{option_rows[0].id}", op_type="rebook")
        operation = await operation_out(session, op)

    trip.status = TripStatus.DISRUPTED.value
    await record_audit(session, principal=principal, action="disruption.propose", resource_type="trip", resource_id=str(trip.id),
                       decision=f"allow:{decision.rule_ids[0]}", outcome="proposed",
                       details={"event": event.external_event_id, "alternatives": len(alternatives)})
    await session.commit()
    return DisruptionProposalOut(impact=impact, alternatives=alternatives, operation=operation)
