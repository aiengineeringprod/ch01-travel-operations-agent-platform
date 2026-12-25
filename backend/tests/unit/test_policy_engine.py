import uuid

import pytest
from app.core.auth import Principal
from app.core.policy import BuiltinPolicyEngine

T_A = uuid.UUID("00000000-0000-4000-8000-000000000001")
T_B = uuid.UUID("00000000-0000-4000-8000-000000000002")
T_ACME = uuid.UUID("00000000-0000-4000-8000-000000000003")
A = uuid.UUID("00000000-0000-4000-8000-0000000000a1")
B = uuid.UUID("00000000-0000-4000-8000-0000000000b1")
C = uuid.UUID("00000000-0000-4000-8000-0000000000c1")
S = uuid.UUID("00000000-0000-4000-8000-0000000000d1")


def p(actor, tenant, kind, role):
    return Principal(actor_id=actor, tenant_id=tenant, tenant_kind=kind, role=role, display_name="x")


TRAVELER_A = p(A, T_A, "traveler", "traveler")
TRAVELER_B = p(B, T_B, "traveler", "traveler")
COORD = p(C, T_ACME, "corporate", "coordinator")
SUP = p(S, T_ACME, "corporate", "supervisor")
engine = BuiltinPolicyEngine()


def test_owner_reads_own_trip_and_other_traveler_cannot():
    res = {"tenant_id": T_A, "owner_id": A}
    assert engine.evaluate("trip.read", TRAVELER_A, res).allowed
    assert not engine.evaluate("trip.read", TRAVELER_B, res).allowed


def test_cross_tenant_corporate_supervisor_cannot_read_traveler_trip():
    assert not engine.evaluate("trip.read", SUP, {"tenant_id": T_A, "owner_id": A}).allowed


def test_corporate_coordinator_reads_tenant_trip_not_foreign_trip():
    assert engine.evaluate("trip.read", COORD, {"tenant_id": T_ACME, "owner_id": A}).allowed
    assert not engine.evaluate("trip.read", COORD, {"tenant_id": T_A, "owner_id": A}).allowed


@pytest.mark.parametrize(
    "principal,action,resource,allowed",
    [
        (TRAVELER_A, "operation.approve", {"tenant_id": T_A, "owner_id": A, "requester_id": A, "operation_type": "book"}, True),
        (COORD, "operation.approve", {"tenant_id": T_ACME, "owner_id": A, "requester_id": C, "operation_type": "book"}, False),
        (SUP, "operation.approve", {"tenant_id": T_ACME, "owner_id": A, "requester_id": C, "operation_type": "book"}, True),
        (SUP, "operation.approve", {"tenant_id": T_ACME, "owner_id": A, "requester_id": S, "operation_type": "book"}, False),
        (TRAVELER_A, "operation.approve", {"tenant_id": T_A, "owner_id": A, "requester_id": A, "operation_type": "refund"}, False),
        (SUP, "operation.approve", {"tenant_id": T_ACME, "owner_id": A, "requester_id": C, "operation_type": "refund"}, True),
        (COORD, "supplier_event.ingest", {}, False),
        (SUP, "supplier_event.ingest", {}, True),
        (TRAVELER_A, "audit.read", {"tenant_id": T_A}, False),
        (SUP, "audit.read", {"tenant_id": T_ACME}, True),
        (TRAVELER_A, "booking.execute", {"approval_verified": False}, False),
        (TRAVELER_A, "booking.execute", {"approval_verified": True}, True),
        (TRAVELER_A, "unknown.action", {}, False),
    ],
)
def test_policy_matrix(principal, action, resource, allowed):
    decision = engine.evaluate(action, principal, resource)
    assert decision.allowed is allowed
    assert decision.rule_ids, "every decision must cite a rule for audit"


def test_decision_names_engine_for_audit():
    assert engine.evaluate("trip.create", TRAVELER_A, {}).engine == "builtin"
