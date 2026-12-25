"""Trip routes: plan a trip, read and list trips, select an option, timeline."""

from __future__ import annotations

import uuid
from typing import Annotated

from app.api.deps import OrchestratorDep, PagingDep, PrincipalDep, SessionDep
from app.core.errors import AppError
from app.db.repositories import TenantRepository
from app.domain.schemas import OperationOut, Page, ProblemDetail, Timeline, TripDetail, TripPlanRequest
from app.services import trips as trip_service
from app.services.operations import operation_out
from fastapi import APIRouter, Header, Response

router = APIRouter(prefix="/v1/trips", tags=["trips"])
ERRORS = {401: {"model": ProblemDetail}, 403: {"model": ProblemDetail}, 404: {"model": ProblemDetail}, 409: {"model": ProblemDetail}, 422: {"model": ProblemDetail}}


@router.post(
    "/plan",
    status_code=201,
    response_model=TripDetail,
    summary="Create a trip request and run intake, retrieval, planning and policy checks",
    description="Validates and persists the request, then runs the LangGraph workflow until it pauses for traveller selection. Missing mandatory constraints leave the trip in status planning with explicit unknowns.",
    responses=ERRORS,
)
async def plan_trip(body: TripPlanRequest, principal: PrincipalDep, session: SessionDep, orchestrator: OrchestratorDep) -> TripDetail:
    if principal.role == "supervisor":
        raise AppError(403, "Forbidden", "policy-denied", "Supervisors do not create trip requests.")
    trip = await trip_service.create_trip(session, principal, body.request_text)
    await orchestrator.start(principal, trip.id)
    await session.refresh(trip)
    return await trip_service.build_trip_detail(session, trip)


@router.get("", response_model=Page[TripDetail], summary="List trips visible to the caller", responses=ERRORS)
async def list_trips(principal: PrincipalDep, session: SessionDep, paging: PagingDep) -> Page[TripDetail]:
    rows, total = await trip_service.list_trips(session, principal, paging.limit, paging.offset)
    items = [await trip_service.build_trip_detail(session, t) for t in rows]
    return Page[TripDetail](items=items, total=total, limit=paging.limit, offset=paging.offset)


@router.get("/{trip_id}", response_model=TripDetail, summary="Get one trip (404 when not visible to the caller)", responses=ERRORS)
async def get_trip(trip_id: uuid.UUID, principal: PrincipalDep, session: SessionDep) -> TripDetail:
    trip = await trip_service.get_visible_trip(session, principal, trip_id)
    return await trip_service.build_trip_detail(session, trip)


@router.post(
    "/{trip_id}/options/{option_id}/select",
    response_model=OperationOut,
    summary="Select an option; creates a PROPOSED booking awaiting approval",
    description="Optional Idempotency-Key header. Repeating the same key returns the original operation with 200 and creates no second booking. Violating options are refused with 403.",
    responses={**ERRORS, 200: {"model": OperationOut, "description": "Replay of an existing operation"}},
)
async def select_option(
    trip_id: uuid.UUID,
    option_id: uuid.UUID,
    principal: PrincipalDep,
    session: SessionDep,
    orchestrator: OrchestratorDep,
    response: Response,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key", min_length=8, max_length=120, description="Client-generated key for safe retries")] = None,
) -> OperationOut:
    key = idempotency_key or f"select:{trip_id}:{option_id}"
    existing = await TenantRepository(session, principal.tenant_id).get_operation_by_key(key)
    response.status_code = 200 if existing is not None else 201
    op = await trip_service.select_option(session, orchestrator, principal, trip_id, option_id, idempotency_key)
    return await operation_out(session, op)


@router.get("/{trip_id}/timeline", response_model=Timeline, summary="Traveller timeline: transitions, decisions and audit events", responses=ERRORS)
async def timeline(trip_id: uuid.UUID, principal: PrincipalDep, session: SessionDep) -> Timeline:
    trip = await trip_service.get_visible_trip(session, principal, trip_id)
    return await trip_service.build_timeline(session, trip)

