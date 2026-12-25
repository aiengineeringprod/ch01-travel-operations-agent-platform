"""Authorization policy behind an isolated interface.

The built-in engine is plain Python so it is unit-testable and needs no sidecar.
An OPA adapter can implement the same ``PolicyEngine`` protocol later; nothing outside
this module knows which engine is active.
"""

from __future__ import annotations

from typing import Any, Protocol
from uuid import UUID

from app.core.auth import Principal
from pydantic import BaseModel, Field


class PolicyDecision(BaseModel):
    allowed: bool
    action: str
    reason: str
    rule_ids: list[str] = Field(default_factory=list)
    engine: str = "builtin"


class PolicyEngine(Protocol):
    def evaluate(self, action: str, principal: Principal, resource: dict[str, Any]) -> PolicyDecision: ...


def _same_tenant(principal: Principal, resource: dict[str, Any]) -> bool:
    return principal.tenant_id == resource.get("tenant_id")


class BuiltinPolicyEngine:
    """Rules are named so audit records and tests can cite them."""

    name = "builtin"

    def evaluate(self, action: str, principal: Principal, resource: dict[str, Any]) -> PolicyDecision:
        handler = getattr(self, f"_{action.replace('.', '_')}", None)
        if handler is None:
            return self._deny(action, "unknown-action", "Action is not covered by policy.")
        return handler(principal, resource)

    # helpers -----------------------------------------------------------
    def _allow(self, action: str, reason: str, *rules: str) -> PolicyDecision:
        return PolicyDecision(allowed=True, action=action, reason=reason, rule_ids=list(rules), engine=self.name)

    def _deny(self, action: str, rule: str, reason: str) -> PolicyDecision:
        return PolicyDecision(allowed=False, action=action, reason=reason, rule_ids=[rule], engine=self.name)

    def _owns(self, principal: Principal, resource: dict[str, Any]) -> bool:
        owner: UUID | None = resource.get("owner_id")
        return owner is not None and principal.actor_id == owner

    # trips --------------------------------------------------------------
    def _trip_read(self, p: Principal, r: dict[str, Any]) -> PolicyDecision:
        if not _same_tenant(p, r):
            return self._deny("trip.read", "tenant-isolation", "Resource is outside the caller's tenant.")
        if self._owns(p, r):
            return self._allow("trip.read", "owner may read own trip", "owner-read")
        if p.tenant_kind == "corporate" and p.role in {"coordinator", "supervisor"}:
            return self._allow("trip.read", "corporate coordinator/supervisor may read tenant trips", "corp-read")
        return self._deny("trip.read", "owner-only", "Only the owner or a corporate coordinator may read this trip.")

    def _trip_create(self, p: Principal, r: dict[str, Any]) -> PolicyDecision:
        if p.role in {"traveler", "coordinator"}:
            return self._allow("trip.create", "role may create trip requests", "role-create")
        return self._deny("trip.create", "role-create", "Supervisors do not create trip requests.")

    def _option_select(self, p: Principal, r: dict[str, Any]) -> PolicyDecision:
        if not _same_tenant(p, r):
            return self._deny("option.select", "tenant-isolation", "Resource is outside the caller's tenant.")
        if p.role == "traveler" and self._owns(p, r):
            return self._allow("option.select", "traveler selects an option on own trip", "owner-select")
        if p.role == "coordinator" and p.tenant_kind == "corporate":
            return self._allow("option.select", "coordinator selects an option for tenant trip", "corp-select")
        return self._deny("option.select", "role-select", "Caller may not select options on this trip.")

    # operations -----------------------------------------------------------
    def _operation_approve(self, p: Principal, r: dict[str, Any]) -> PolicyDecision:
        if not _same_tenant(p, r):
            return self._deny("operation.approve", "tenant-isolation", "Resource is outside the caller's tenant.")
        op_type = r.get("operation_type")
        if op_type == "refund":
            if p.role == "supervisor":
                return self._allow("operation.approve", "supervisor approves refund", "refund-supervisor")
            return self._deny("operation.approve", "refund-supervisor", "Refunds need a supervisor.")
        if p.role == "traveler" and self._owns(p, r) and r.get("requester_id") == p.actor_id:
            return self._allow("operation.approve", "traveler consents to own booking", "traveler-consent")
        if p.role == "supervisor" and p.tenant_kind == "corporate" and r.get("requester_id") != p.actor_id:
            return self._allow("operation.approve", "supervisor approves non-self-requested operation", "separation-of-duties")
        return self._deny("operation.approve", "approver-eligibility", "Caller may not approve this operation.")

    def _operation_reconcile(self, p: Principal, r: dict[str, Any]) -> PolicyDecision:
        if not _same_tenant(p, r):
            return self._deny("operation.reconcile", "tenant-isolation", "Resource is outside the caller's tenant.")
        if p.role == "supervisor" or self._owns(p, r):
            return self._allow("operation.reconcile", "reconciliation allowed", "reconcile")
        return self._deny("operation.reconcile", "reconcile-eligibility", "Caller may not reconcile this operation.")

    def _operation_cancel_request(self, p: Principal, r: dict[str, Any]) -> PolicyDecision:
        if not _same_tenant(p, r):
            return self._deny("operation.cancel_request", "tenant-isolation", "Resource is outside the caller's tenant.")
        if (p.role == "traveler" and self._owns(p, r)) or p.role == "coordinator":
            return self._allow("operation.cancel_request", "cancellation may be proposed", "cancel-propose")
        return self._deny("operation.cancel_request", "cancel-eligibility", "Caller may not propose cancellations.")

    def _booking_execute(self, p: Principal, r: dict[str, Any]) -> PolicyDecision:
        if r.get("approval_verified") is True:
            return self._allow("booking.execute", "approval verified and bound to operation", "approval-bound")
        return self._deny("booking.execute", "approval-required", "Booking mutation needs a verified approval.")

    # platform administration ------------------------------------------------
    def _supplier_event_ingest(self, p: Principal, r: dict[str, Any]) -> PolicyDecision:
        if p.role == "supervisor":
            return self._allow("supplier_event.ingest", "supervisor may ingest supplier events", "ops-ingest")
        return self._deny("supplier_event.ingest", "ops-ingest", "Only supervisors may ingest supplier events.")

    def _ingestion_run(self, p: Principal, r: dict[str, Any]) -> PolicyDecision:
        if p.role == "supervisor":
            return self._allow("ingestion.run", "supervisor may run ingestion", "ops-ingest")
        return self._deny("ingestion.run", "ops-ingest", "Only supervisors may run ingestion.")

    def _audit_read(self, p: Principal, r: dict[str, Any]) -> PolicyDecision:
        if p.role == "supervisor" and _same_tenant(p, r):
            return self._allow("audit.read", "supervisor reads tenant audit", "audit-read")
        return self._deny("audit.read", "audit-read", "Only tenant supervisors may read audit records.")

    def _disruption_propose(self, p: Principal, r: dict[str, Any]) -> PolicyDecision:
        if not _same_tenant(p, r):
            return self._deny("disruption.propose", "tenant-isolation", "Resource is outside the caller's tenant.")
        if p.role in {"supervisor", "coordinator"} or self._owns(p, r):
            return self._allow("disruption.propose", "disruption proposals allowed", "disruption")
        return self._deny("disruption.propose", "disruption-eligibility", "Caller may not propose disruption handling.")


_default_engine: PolicyEngine = BuiltinPolicyEngine()


def get_policy_engine() -> PolicyEngine:
    return _default_engine
