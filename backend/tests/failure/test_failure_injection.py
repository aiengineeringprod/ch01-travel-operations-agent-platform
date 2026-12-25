"""Failure injection: supplier timeout, duplicate delivery, database outage, rate limiting."""

import uuid

from app.db.models import SandboxBooking
from app.db.session import get_session_factory
from sqlalchemy import func, select

from tests.helpers import approve, execute, new_key, option_by_kind, plan
from tests.helpers import select as select_option


async def _approved_timeout_op(client, auth):
    trip = await plan(client, auth)
    option = option_by_kind(trip, "hotel", label_contains="Baixa")  # supplier_ref TIMEOUT-HS-LIS-9
    op = (await select_option(client, auth, trip["id"], option["id"], key=new_key())).json()
    token = (await approve(client, auth, op["id"]))["approval_token"]
    return trip, op, token


async def test_supplier_timeout_becomes_unknown_outcome_not_failure_or_retry(client, auth_a):
    _, op, token = await _approved_timeout_op(client, auth_a)
    response = await execute(client, auth_a, op["id"], token)
    assert response.status_code == 200
    body = response.json()
    assert body["state"] == "unknown_outcome"
    assert body["supplier_confirmation"] is None


async def test_unknown_outcome_is_never_blindly_retried(client, auth_a):
    _, op, token = await _approved_timeout_op(client, auth_a)
    await execute(client, auth_a, op["id"], token)
    second = await execute(client, auth_a, op["id"], token)
    assert second.status_code == 409  # approval already consumed; no second supplier call
    async with get_session_factory()() as session:
        count = await session.scalar(select(func.count()).select_from(SandboxBooking).where(SandboxBooking.idempotency_key == f"{op['idempotency_key']}"))
    assert count == 1, "the supplier ledger must hold exactly one booking for the key"


async def test_reconciliation_resolves_unknown_outcome_from_supplier_ledger(client, auth_a):
    _, op, token = await _approved_timeout_op(client, auth_a)
    await execute(client, auth_a, op["id"], token)
    reconciled = await client.post(f"/v1/operations/{op['id']}/reconcile", headers=auth_a)
    assert reconciled.status_code == 200
    body = reconciled.json()
    assert body["state"] == "succeeded"
    assert body["supplier_confirmation"]["reference"].startswith("CNF-")


async def test_reconcile_is_refused_for_operations_not_in_unknown_outcome(client, auth_a):
    trip = await plan(client, auth_a)
    option = option_by_kind(trip, "rail")
    op = (await select_option(client, auth_a, trip["id"], option["id"], key=new_key())).json()
    response = await client.post(f"/v1/operations/{op['id']}/reconcile", headers=auth_a)
    assert response.status_code == 409


async def test_sold_out_supplier_rejection_ends_in_failed(client, auth_a):
    trip = await plan(client, auth_a)
    option = option_by_kind(trip, "hotel", label_contains="sold-out")  # SOLDOUT-TR-LIS-3
    op = (await select_option(client, auth_a, trip["id"], option["id"], key=new_key())).json()
    token = (await approve(client, auth_a, op["id"]))["approval_token"]
    body = (await execute(client, auth_a, op["id"], token)).json()
    assert body["state"] == "failed" and body["supplier_confirmation"] is None


async def test_duplicate_supplier_event_delivery_has_no_second_effect(client, auth_sup):
    event = {
        "external_event_id": f"EVT-DUP-{uuid.uuid4().hex[:6]}", "kind": "weather", "supplier": "Met Sandbox Feed",
        "affected_ref": "SL-LIS-100", "severity": "high", "location": "Lisbon",
        "event_time": "2027-01-02T06:00:00Z", "summary": "Duplicate delivery test event",
    }
    first = await client.post("/v1/supplier-events", json=event, headers=auth_sup)
    second = await client.post("/v1/supplier-events", json=event, headers=auth_sup)
    assert first.status_code == 201 and second.status_code == 200
    assert first.json()["id"] == second.json()["id"]


async def test_database_outage_makes_readiness_fail_not_crash(client, monkeypatch):
    import app.main as main

    class Broken:
        def connect(self):
            raise ConnectionError("postgres unreachable")

    monkeypatch.setattr(main, "get_engine", lambda: Broken())
    response = await client.get("/readyz")
    assert response.status_code == 503
    assert response.json()["type"].endswith("database-unavailable")
    monkeypatch.undo()
    assert (await client.get("/healthz")).status_code == 200


async def test_rate_limit_returns_429_with_retry_after(started_app, client, auth_a):
    from app.core.ratelimit import FixedWindowLimiter

    original = started_app.state.limiter
    started_app.state.limiter = FixedWindowLimiter(1)
    try:
        first = await client.post("/v1/trips/plan", json={"request_text": "Berlin from 2027-06-01 to 2027-06-04 budget 900 EUR"}, headers=auth_a)
        second = await client.post("/v1/trips/plan", json={"request_text": "Berlin from 2027-06-01 to 2027-06-04 budget 900 EUR"}, headers=auth_a)
    finally:
        started_app.state.limiter = original
    assert first.status_code == 201
    assert second.status_code == 429 and second.headers["Retry-After"] == "60"
