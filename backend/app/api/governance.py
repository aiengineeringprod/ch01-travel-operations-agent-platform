"""Audit log, ingestion runs, knowledge search and metrics summary."""

from __future__ import annotations

from typing import Annotated

from app.api.deps import OrchestratorDep, PagingDep, PrincipalDep, SessionDep, SettingsDep
from app.core.audit import record_audit
from app.core.errors import AppError
from app.core.policy import get_policy_engine
from app.db.models import IngestionRun
from app.db.repositories import TenantRepository, list_runs
from app.domain.schemas import AuditOut, IngestionRunOut, MetricsSummary, Page, ProblemDetail, SearchResponse, SearchResult
from app.ingestion.pipeline import run_ingestion
from app.ingestion.retrieval import search_chunks
from fastapi import APIRouter, Query

router = APIRouter(prefix="/v1", tags=["governance"])
ERRORS = {401: {"model": ProblemDetail}, 403: {"model": ProblemDetail}, 422: {"model": ProblemDetail}}


@router.get("/audit", response_model=Page[AuditOut], summary="Tenant audit log (supervisor only)", responses=ERRORS)
async def audit(principal: PrincipalDep, session: SessionDep, paging: PagingDep) -> Page[AuditOut]:
    decision = get_policy_engine().evaluate("audit.read", principal, {"tenant_id": principal.tenant_id})
    if not decision.allowed:
        raise AppError(403, "Forbidden", "policy-denied", decision.reason)
    rows, total = await TenantRepository(session, principal.tenant_id).list_audit(paging.limit, paging.offset)
    items = [
        AuditOut(id=r.id, at=r.at, actor_id=r.actor_id, action=r.action, resource_type=r.resource_type, resource_id=r.resource_id,
                 policy_decision=r.policy_decision, approval_id=r.approval_id, outcome=r.outcome, trace_id=r.trace_id)
        for r in rows
    ]
    return Page[AuditOut](items=items, total=total, limit=paging.limit, offset=paging.offset)


def _run_out(run: IngestionRun) -> IngestionRunOut:
    return IngestionRunOut(id=run.id, status=run.status, documents=run.documents, chunks=run.chunks, embedder=run.embedder,
                           started_at=run.started_at, finished_at=run.finished_at)


@router.get("/ingestion/runs", response_model=Page[IngestionRunOut], summary="List ingestion runs", responses=ERRORS)
async def runs(principal: PrincipalDep, session: SessionDep, paging: PagingDep) -> Page[IngestionRunOut]:
    rows, total = await list_runs(session, paging.limit, paging.offset)
    return Page[IngestionRunOut](items=[_run_out(r) for r in rows], total=total, limit=paging.limit, offset=paging.offset)


@router.post("/ingestion/runs", status_code=201, response_model=IngestionRunOut,
             summary="Run the document ingestion pipeline (supervisor only)", responses=ERRORS)
async def start_run(principal: PrincipalDep, session: SessionDep, settings: SettingsDep, orchestrator: OrchestratorDep) -> IngestionRunOut:
    decision = get_policy_engine().evaluate("ingestion.run", principal, {})
    if not decision.allowed:
        raise AppError(403, "Forbidden", "policy-denied", decision.reason)
    run = await run_ingestion(session, settings, orchestrator.embedder)
    await record_audit(session, principal=principal, action="ingestion.run", resource_type="ingestion_run", resource_id=str(run.id),
                       decision=f"allow:{decision.rule_ids[0] if decision.rule_ids else 'ops'}", outcome=run.status)
    await session.commit()
    return _run_out(run)


@router.get("/knowledge/search", response_model=SearchResponse, summary="Search ingested documents (cited, untrusted data)", responses=ERRORS)
async def knowledge_search(principal: PrincipalDep, session: SessionDep, orchestrator: OrchestratorDep,
                           q: Annotated[str, Query(min_length=2, max_length=300, description="Search text")],
                           limit: Annotated[int, Query(ge=1, le=10)] = 5) -> SearchResponse:
    rows = await search_chunks(session, orchestrator.embedder, q, limit=limit)
    return SearchResponse(query=q, results=[SearchResult(**r) for r in rows])


@router.get("/metrics/summary", response_model=MetricsSummary, summary="Operational counters for the caller's tenant", responses=ERRORS)
async def metrics_summary(principal: PrincipalDep, session: SessionDep) -> MetricsSummary:
    repo = TenantRepository(session, principal.tenant_id)
    by_state = await repo.count_operations_by_state()
    states = {s: by_state.get(s, 0) for s in ["proposed", "approved", "executing", "succeeded", "failed", "unknown_outcome", "rejected", "cancelled"]}
    approvals = (await repo.list_approvals(1, 0))[1]
    return MetricsSummary(
        trips_total=await repo.count_trips(),
        approvals_total=approvals,
        policy_denials=await repo.count_denials(),
        unknown_outcomes=states["unknown_outcome"],
        operations_by_state=states,
    )
