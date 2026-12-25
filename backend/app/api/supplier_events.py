"""Supplier and weather events (idempotent ingestion) and disruption proposals."""

from __future__ import annotations

import uuid

from app.api.deps import PagingDep, PrincipalDep, SessionDep
from app.db.repositories import list_events
from app.domain.schemas import DisruptionEventOut, DisruptionProposalOut, Page, ProblemDetail, SupplierEventIn
from app.services import disruptions as disruption_service
from fastapi import APIRouter, Response

router = APIRouter(prefix="/v1", tags=["disruptions"])
ERRORS = {401: {"model": ProblemDetail}, 403: {"model": ProblemDetail}, 404: {"model": ProblemDetail}, 409: {"model": ProblemDetail}, 422: {"model": ProblemDetail}}


def _out(e) -> DisruptionEventOut:
    return DisruptionEventOut(id=e.id, external_event_id=e.external_event_id, kind=e.kind, supplier=e.supplier, affected_ref=e.affected_ref,
                              severity=e.severity, location=e.location, event_time=e.event_time, summary=e.summary, ingested_at=e.ingested_at)


@router.post(
    "/supplier-events",
    response_model=DisruptionEventOut,
    summary="Ingest a supplier or weather event (supervisor only, idempotent on external_event_id)",
    description="Duplicate deliveries return the original event with 200 and cause no second effect. Event payloads are stored as untrusted data.",
    responses={**ERRORS, 200: {"model": DisruptionEventOut, "description": "Duplicate delivery"}},
    status_code=201,
)
async def ingest_event(body: SupplierEventIn, principal: PrincipalDep, session: SessionDep, response: Response) -> DisruptionEventOut:
    event, created = await disruption_service.ingest_event(session, principal, body)
    response.status_code = 201 if created else 200
    return _out(event)


@router.get("/supplier-events", response_model=Page[DisruptionEventOut], summary="List ingested supplier events", responses=ERRORS)
async def list_supplier_events(principal: PrincipalDep, session: SessionDep, paging: PagingDep) -> Page[DisruptionEventOut]:
    rows, total = await list_events(session, paging.limit, paging.offset)
    return Page[DisruptionEventOut](items=[_out(e) for e in rows], total=total, limit=paging.limit, offset=paging.offset)


@router.post(
    "/trips/{trip_id}/disruptions/{event_id}/proposals",
    response_model=DisruptionProposalOut,
    summary="Assess impact of an event on a trip and propose alternatives (approval still required)",
    responses=ERRORS,
)
async def propose(trip_id: uuid.UUID, event_id: uuid.UUID, principal: PrincipalDep, session: SessionDep) -> DisruptionProposalOut:
    return await disruption_service.propose_disruption(session, principal, trip_id, event_id)
