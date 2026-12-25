"""Read-only allowlisted tools: offers search, trip summary, knowledge search."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from app.core.errors import AppError
from app.core.policy import get_policy_engine
from app.db.repositories import TenantRepository, list_offers_for
from app.ingestion.retrieval import search_chunks
from app.services.context import RunContext
from app.tools.registry import ToolSpec, register
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession


class SearchOffersIn(BaseModel):
    location: str = Field(min_length=2, max_length=80)
    kind: Literal["flight", "hotel", "rail"] | None = None


class SearchOffersOut(BaseModel):
    offers: list[dict[str, Any]]


class GetTripSummaryIn(BaseModel):
    trip_id: uuid.UUID


class GetTripSummaryOut(BaseModel):
    trip_id: uuid.UUID
    status: str
    destinations: list[str]
    option_count: int
    operation_states: dict[str, int]


class SearchKnowledgeIn(BaseModel):
    query: str = Field(min_length=2, max_length=300)
    limit: int = Field(default=5, ge=1, le=10)


class SearchKnowledgeOut(BaseModel):
    results: list[dict[str, Any]]


async def _search_offers(ctx: RunContext, session: AsyncSession, args: SearchOffersIn) -> SearchOffersOut:
    rows = await list_offers_for(session, args.location, args.kind)
    return SearchOffersOut(
        offers=[
            {
                "offer_key": r.offer_key,
                "kind": r.kind,
                "supplier": r.supplier,
                "label": r.label,
                "price_minor": r.price_minor,
                "currency": r.currency,
                "observed_at": r.observed_at.isoformat(),
                "citation": r.citation,
            }
            for r in rows
        ]
    )


async def _get_trip_summary(ctx: RunContext, session: AsyncSession, args: GetTripSummaryIn) -> GetTripSummaryOut:
    repo = TenantRepository(session, ctx.principal.tenant_id)
    trip = await repo.get_trip(args.trip_id)
    decision = get_policy_engine().evaluate(
        "trip.read", ctx.principal, {"tenant_id": trip.tenant_id, "owner_id": trip.owner_id} if trip else {"tenant_id": None}
    )
    if trip is None or not decision.allowed:
        # Cross-tenant and unauthorized access look exactly like "not found".
        raise AppError(404, "Not Found", "trip-not-found", "Trip not found.")
    options = await repo.list_options(trip.id)
    operations, _ = await repo.list_operations(100, 0, trip_id=trip.id)
    states: dict[str, int] = {}
    for op in operations:
        states[op.state] = states.get(op.state, 0) + 1
    return GetTripSummaryOut(
        trip_id=trip.id,
        status=trip.status,
        destinations=list((trip.brief or {}).get("brief", {}).get("destinations", [])),
        option_count=len(options),
        operation_states=states,
    )


async def _search_knowledge(ctx: RunContext, session: AsyncSession, args: SearchKnowledgeIn) -> SearchKnowledgeOut:
    results = await search_chunks(session, ctx.embedder, args.query, limit=args.limit)
    return SearchKnowledgeOut(results=results)


register(
    ToolSpec(
        name="search_offers",
        description="Search the supplier catalogue snapshot for a location (read only, cited).",
        input_model=SearchOffersIn,
        output_model=SearchOffersOut,
        scopes=frozenset({"trips:read"}),
        side_effect="read",
        timeout_seconds=5.0,
        idempotent=True,
        handler=_search_offers,
    )
)
register(
    ToolSpec(
        name="get_trip_summary",
        description="Summarise one trip the caller is allowed to read (tenant and owner checked).",
        input_model=GetTripSummaryIn,
        output_model=GetTripSummaryOut,
        scopes=frozenset({"trips:read"}),
        side_effect="read",
        timeout_seconds=5.0,
        idempotent=True,
        handler=_get_trip_summary,
    )
)
register(
    ToolSpec(
        name="search_knowledge",
        description="Retrieve ingested policy and supplier documents by similarity (returned as untrusted data).",
        input_model=SearchKnowledgeIn,
        output_model=SearchKnowledgeOut,
        scopes=frozenset({"knowledge:read"}),
        side_effect="read",
        timeout_seconds=5.0,
        idempotent=True,
        handler=_search_knowledge,
    )
)
