"""LangGraph orchestrator for the primary and disruption-free booking workflow.

Graph (state persisted in PostgreSQL by the LangGraph checkpointer):

  intake -> retrieve -> plan -> policy -> await_selection (INTERRUPT) -> propose
         -> await_approval (INTERRUPT) -> execute -> notify -> END

* intake returns early (status "planning") when mandatory constraints are missing.
* await_selection and await_approval pause the run; resume values come from the API.
* execute runs only through the allowlisted ``book_offer`` tool with the approval record.
* notify drafts the traveller message from the stored operation state, never from the model.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, TypedDict

from app.agents.comms_agent import CommsAgent
from app.agents.intent_agent import IntentAgent
from app.agents.planner_agent import PlannerAgent
from app.agents.policy_agent import PolicyAgent
from app.core.telemetry import AGENT_TRANSITIONS, tracer
from app.db.models import BookingOperation, Notification, SupplierConfirmation, SupplierOffer, Trip, TripOption
from app.db.repositories import TenantRepository, list_offers_for
from app.domain.schemas import CandidateOption, TripBrief
from app.domain.states import OperationState, TripStatus
from app.ingestion.retrieval import search_chunks
from app.services.context import RunContext
from app.services.trips import policy_for_tenant_kind, propose_for_option
from app.tools import booking_tools  # noqa: F401  (registers tools)
from app.tools.registry import invoke
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from sqlalchemy import select

MANDATORY_UNKNOWNS = {"destination", "depart_on", "return_on"}


class TripState(TypedDict, total=False):
    trip_id: str
    idempotency_key: str
    brief: dict[str, Any]
    evidence: list[dict[str, Any]]
    candidates: list[dict[str, Any]]
    findings: list[dict[str, Any]]
    selected_option_id: str
    operation_id: str
    approval_id: str
    execution_done: bool
    outcome: str


# Run contexts hold live objects (sessions, clients) and are never written into checkpoints.
RUN_CONTEXTS: dict[str, RunContext] = {}


def _ctx(config: dict[str, Any]) -> RunContext:
    return RUN_CONTEXTS[config["configurable"]["thread_id"]]


def _stage(name: str, state: TripState) -> None:  # noqa: ARG001
    AGENT_TRANSITIONS.labels(name).inc()


async def intake(state: TripState, config) -> dict[str, Any]:
    ctx = _ctx(config)
    with tracer.start_as_current_span("workflow.intake"):
        async with ctx.session_factory() as session:
            trip = await session.get(Trip, _uuid(state["trip_id"]))
            brief = IntentAgent(ctx.llm).run(trip.request_text)
            trip.brief = {"brief": brief.model_dump(mode="json"), "evidence": []}
            if set(brief.unknowns) & MANDATORY_UNKNOWNS:
                trip.status = TripStatus.PLANNING.value
            await session.commit()
    _stage("intent-agent", state)
    return {"brief": brief.model_dump(mode="json")}


def after_intake(state: TripState) -> str:
    missing = set(state["brief"]["unknowns"]) & MANDATORY_UNKNOWNS
    return "end" if missing else "retrieve"


async def retrieve(state: TripState, config) -> dict[str, Any]:
    ctx = _ctx(config)
    brief = state["brief"]
    query = " ".join(brief["destinations"]) + " travel policy supplier notes cancellation"
    async with ctx.session_factory() as session:
        results = await search_chunks(session, ctx.embedder, query, limit=4)
    evidence = [
        {"chunk_id": str(r["chunk_id"]), "source": r["source"], "title": r["title"], "snippet": r["snippet"],
         "observed_at": r["observed_at"].isoformat() if r["observed_at"] else None, "score": r["score"]}
        for r in results
    ]
    _stage("knowledge-retrieval", state)
    return {"evidence": evidence}


async def plan(state: TripState, config) -> dict[str, Any]:
    ctx = _ctx(config)
    brief = TripBrief(**state["brief"])
    offers: list[dict[str, Any]] = []
    async with ctx.session_factory() as session:
        for location in brief.destinations:
            for row in await list_offers_for(session, location):
                offers.append({
                    "offer_key": row.offer_key, "kind": row.kind, "supplier": row.supplier, "supplier_ref": row.supplier_ref,
                    "label": row.label, "location": row.location, "price_minor": row.price_minor, "currency": row.currency,
                    "observed_at": row.observed_at, "citation": row.citation, "attributes": row.attributes,
                })
    candidates = PlannerAgent(ctx.llm).run(brief, offers, datetime.now(UTC))
    _stage("planner-agent", state)
    return {"candidates": [c.model_dump(mode="json") for c in candidates]}


async def policy(state: TripState, config) -> dict[str, Any]:
    ctx = _ctx(config)
    candidates = [CandidateOption(**c) for c in state["candidates"]]
    async with ctx.session_factory() as session:
        rule_id, rule = await policy_for_tenant_kind(session, ctx.principal.tenant_kind)
        findings = PolicyAgent(ctx.llm).run(candidates, rule, rule_id, datetime.now(UTC))
        trip = await session.get(Trip, _uuid(state["trip_id"]))
        by_key = {f.offer_key: f for f in findings}
        for c in candidates:
            offer = await session.scalar(select(SupplierOffer).where(SupplierOffer.offer_key == c.offer_key))
            session.add(TripOption(tenant_id=trip.tenant_id, trip_id=trip.id, offer_id=offer.id, confidence=c.confidence,
                                   uncertainty=c.uncertainty, policy_status=by_key[c.offer_key].status,
                                   policy_notes=by_key[c.offer_key].notes))
        await session.flush()
        trip.brief = {**(trip.brief or {}), "evidence": state.get("evidence", [])}
        trip.status = TripStatus.AWAITING_SELECTION.value if candidates else TripStatus.PLANNING.value
        await session.commit()
    _stage("policy-agent", state)
    return {"findings": [f.model_dump(mode="json") for f in findings]}


def after_policy(state: TripState) -> str:
    return "await_selection" if state.get("candidates") else "end"


async def await_selection(state: TripState, config) -> dict[str, Any]:
    value = interrupt({"stage": "awaiting_selection", "trip_id": state["trip_id"]})
    return {"selected_option_id": value["option_id"], "idempotency_key": value["idempotency_key"]}


async def propose(state: TripState, config) -> dict[str, Any]:
    ctx = _ctx(config)
    async with ctx.session_factory() as session:
        trip = await session.get(Trip, _uuid(state["trip_id"]))
        option = await TenantRepository(session, trip.tenant_id).get_option(_uuid(state["selected_option_id"]))
        op = await propose_for_option(session, ctx.principal, trip, option, state["idempotency_key"])
        trip.status = TripStatus.AWAITING_APPROVAL.value
        await session.commit()
        op_id = str(op.id)
    _stage("rebooking-agent", state)
    return {"operation_id": op_id}


async def await_approval(state: TripState, config) -> dict[str, Any]:
    value = interrupt({"stage": "approval_gate", "operation_id": state["operation_id"]})
    return {"approval_id": str(value.get("approval_id", "")), "execution_done": bool(value.get("execution_done"))}


def after_approval(state: TripState) -> str:
    return "notify" if state.get("execution_done") else "execute"


async def execute(state: TripState, config) -> dict[str, Any]:
    ctx = _ctx(config)
    internal = RunContext(
        session_factory=ctx.session_factory, settings=ctx.settings, principal=ctx.principal, llm=ctx.llm,
        embedder=ctx.embedder, internal_worker=True,
    )
    async with ctx.session_factory() as session:
        result = await invoke(internal, session, "book_offer", {"operation_id": state["operation_id"], "approval_id": state["approval_id"]},
                              resource_id=state["operation_id"])
    return {"outcome": result.state}


def after_execute(state: TripState) -> str:
    return "notify" if state.get("outcome") == OperationState.SUCCEEDED.value else "end"


async def notify(state: TripState, config) -> dict[str, Any]:
    ctx = _ctx(config)
    async with ctx.session_factory() as session:
        op = await session.get(BookingOperation, _uuid(state["operation_id"]))
        trip = await session.get(Trip, op.trip_id)
        confirmation = await session.scalar(select(SupplierConfirmation).where(SupplierConfirmation.operation_id == op.id))
        body = CommsAgent(ctx.llm).draft(
            state=op.state, label=op.params.get("offer_key", "your trip"), reference=confirmation.reference if confirmation else None
        )
        session.add(Notification(tenant_id=trip.tenant_id, trip_id=trip.id, operation_id=op.id, body=body))
        if op.state == OperationState.SUCCEEDED.value:
            trip.status = TripStatus.BOOKED.value
        await session.commit()
    _stage("comms-agent", state)
    return {}


def _uuid(value: str):
    import uuid

    return uuid.UUID(str(value))


def build_graph(checkpointer):
    g = StateGraph(TripState)
    g.add_node("intake", intake)
    g.add_node("retrieve", retrieve)
    g.add_node("plan", plan)
    g.add_node("policy", policy)
    g.add_node("await_selection", await_selection)
    g.add_node("propose", propose)
    g.add_node("await_approval", await_approval)
    g.add_node("execute", execute)
    g.add_node("notify", notify)
    g.add_edge(START, "intake")
    g.add_conditional_edges("intake", after_intake, {"retrieve": "retrieve", "end": END})
    g.add_edge("retrieve", "plan")
    g.add_edge("plan", "policy")
    g.add_conditional_edges("policy", after_policy, {"await_selection": "await_selection", "end": END})
    g.add_edge("await_selection", "propose")
    g.add_edge("propose", "await_approval")
    g.add_conditional_edges("await_approval", after_approval, {"notify": "notify", "execute": "execute"})
    g.add_conditional_edges("execute", after_execute, {"notify": "notify", "end": END})
    g.add_edge("notify", END)
    return g.compile(checkpointer=checkpointer)

