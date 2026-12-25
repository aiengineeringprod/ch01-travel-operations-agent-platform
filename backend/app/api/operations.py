"""Operations and approvals: list, read, approve (issues a single-use token), execute with token, reconcile, cancel-request."""

from __future__ import annotations

import uuid

from app.api.deps import OrchestratorDep, PagingDep, PrincipalDep, SessionDep, SettingsDep
from app.core.errors import AppError
from app.db.models import Approval, BookingOperation
from app.db.repositories import TenantRepository
from app.domain.schemas import ApprovalRecord, ApproveResponse, ExecuteWithTokenRequest, OperationOut, Page, ProblemDetail
from app.services import operations as ops
from app.services.approvals import hash_token
from app.services.context import RunContext
from app.services.trips import get_visible_trip
from app.tools.registry import invoke
from fastapi import APIRouter
from sqlalchemy import select

router = APIRouter(prefix="/v1", tags=["operations"])
ERRORS = {401: {"model": ProblemDetail}, 403: {"model": ProblemDetail}, 404: {"model": ProblemDetail}, 409: {"model": ProblemDetail}, 422: {"model": ProblemDetail}}


async def _visible_operation(session, principal, operation_id: uuid.UUID) -> tuple[BookingOperation, object]:
    op = await TenantRepository(session, principal.tenant_id).get_operation(operation_id)
    if op is None:
        raise AppError(404, "Not Found", "operation-not-found", "Operation not found.")
    trip = await get_visible_trip(session, principal, op.trip_id)
    return op, trip


@router.get("/operations", response_model=Page[OperationOut], summary="List booking operations in the caller's tenant", responses=ERRORS)
async def list_operations(principal: PrincipalDep, session: SessionDep, paging: PagingDep) -> Page[OperationOut]:
    rows, total = await TenantRepository(session, principal.tenant_id).list_operations(paging.limit, paging.offset)
    items = [await ops.operation_out(session, op) for op in rows]
    return Page[OperationOut](items=items, total=total, limit=paging.limit, offset=paging.offset)


@router.get("/operations/{operation_id}", response_model=OperationOut, summary="Get one operation", responses=ERRORS)
async def get_operation(operation_id: uuid.UUID, principal: PrincipalDep, session: SessionDep) -> OperationOut:
    op, _ = await _visible_operation(session, principal, operation_id)
    return await ops.operation_out(session, op)


@router.post(
    "/operations/{operation_id}/approve",
    response_model=ApproveResponse,
    summary="Approve a proposed operation and receive a single-use approval token",
    description="Approval is bound to the exact operation, parameters, amount, currency and expiry. The token is returned once; present it to /execute. Refunds need a supervisor; a requester cannot approve a supervisor-level operation they requested.",
    responses=ERRORS,
)
async def approve(operation_id: uuid.UUID, principal: PrincipalDep, session: SessionDep, settings: SettingsDep) -> ApproveResponse:
    op, trip = await _visible_operation(session, principal, operation_id)
    approval, token = await ops.approve_operation(session, settings, principal, op, trip)
    return ApproveResponse(operation=await ops.operation_out(session, op), approval_token=token, approval_expires_at=approval.expires_at)


@router.post(
    "/operations/{operation_id}/execute",
    response_model=OperationOut,
    summary="Execute an approved operation with its single-use approval token",
    description="Runs the allowlisted book_offer or cancel_booking tool. The token is consumed atomically; reuse returns 409. A supplier timeout ends in unknown_outcome, never a blind retry.",
    responses=ERRORS,
)
async def execute(operation_id: uuid.UUID, body: ExecuteWithTokenRequest, principal: PrincipalDep, session: SessionDep, orchestrator: OrchestratorDep) -> OperationOut:
    op, trip = await _visible_operation(session, principal, operation_id)
    approval = await session.scalar(select(Approval).where(Approval.token_hash == hash_token(body.approval_token)))
    if approval is None or approval.operation_id != op.id:
        raise AppError(403, "Forbidden", "approval-invalid", "The approval token does not belong to this operation.")
    ctx = RunContext(session_factory=orchestrator.session_factory, settings=orchestrator.settings, principal=principal, llm=orchestrator.llm, embedder=orchestrator.embedder)
    tool = {"cancel": "cancel_booking", "refund": "refund_booking"}.get(op.type, "book_offer")
    args: dict = {"operation_id": str(op.id), "approval_token": body.approval_token}
    if body.payment_token:
        args["payment_token"] = body.payment_token
    await invoke(ctx, session, tool, args, resource_id=str(op.id))
    if op.type == "book":  # the trip graph is paused at its approval gate for book operations
        await orchestrator.resume_approval(principal, trip.id, approval.id, execution_done=True)
    await session.refresh(op)
    return await ops.operation_out(session, op)


@router.post(
    "/operations/{operation_id}/refund-request",
    response_model=OperationOut,
    summary="Propose a refund of a succeeded booking (FEATURE_REFUND_EXECUTION only; 404 when OFF)",
    description="Creates a PROPOSED refund operation. Only a supervisor can approve it; execution uses the single-use token like any other operation.",
    responses=ERRORS,
)
async def refund_request(operation_id: uuid.UUID, principal: PrincipalDep, session: SessionDep, settings: SettingsDep) -> OperationOut:
    op, trip = await _visible_operation(session, principal, operation_id)
    refund_op = await ops.propose_refund(session, settings, principal, op, trip)
    return await ops.operation_out(session, refund_op)


@router.post(
    "/operations/{operation_id}/reconcile",
    response_model=OperationOut,
    summary="Resolve an unknown-outcome operation against the supplier ledger",
    responses=ERRORS,
)
async def reconcile(operation_id: uuid.UUID, principal: PrincipalDep, session: SessionDep) -> OperationOut:
    op, trip = await _visible_operation(session, principal, operation_id)
    op = await ops.reconcile_operation(session, principal, op, trip)
    return await ops.operation_out(session, op)


@router.post(
    "/operations/{operation_id}/cancel-request",
    response_model=OperationOut,
    summary="Propose cancellation of a succeeded booking (creates a PROPOSED cancel operation)",
    responses=ERRORS,
)
async def cancel_request(operation_id: uuid.UUID, principal: PrincipalDep, session: SessionDep) -> OperationOut:
    op, trip = await _visible_operation(session, principal, operation_id)
    cancel_op = await ops.request_cancellation(session, principal, op, trip)
    return await ops.operation_out(session, cancel_op)


@router.get("/approvals", response_model=Page[ApprovalRecord], summary="List approvals in the caller's tenant", responses=ERRORS)
async def list_approvals(principal: PrincipalDep, session: SessionDep, paging: PagingDep) -> Page[ApprovalRecord]:
    rows, total = await TenantRepository(session, principal.tenant_id).list_approvals(paging.limit, paging.offset)
    items = [
        ApprovalRecord(approval_id=a.id, operation_id=a.operation_id, requester_id=a.requester_id, approver_id=a.approver_id,
                       action=a.action, amount_minor=a.amount_minor, currency=a.currency, expires_at=a.expires_at, consumed_at=a.consumed_at)
        for a in rows
    ]
    return Page[ApprovalRecord](items=items, total=total, limit=paging.limit, offset=paging.offset)
