"""End-to-end: the primary workflow and three failure paths, driven through the HTTP API."""

from datetime import UTC

import pytest

from tests.helpers import approve, execute, new_key, option_by_kind, plan, select


@pytest.mark.e2e
async def test_primary_workflow_request_to_notification(client, auth_a):
    trip = await plan(client, auth_a)
    assert trip["status"] == "awaiting_selection"
    assert trip["evidence"], "retrieval must attach cited evidence"
    assert all(o["policy_status"] in {"compliant", "violation", "needs_review"} for o in trip["options"])

    option = option_by_kind(trip, "flight", label_contains="Direct")
    op = (await select(client, auth_a, trip["id"], option["id"], key=new_key())).json()
    assert op["state"] == "proposed" and op["approval"] is None

    approved = await approve(client, auth_a, op["id"])
    assert approved["operation"]["state"] == "approved"

    done = await execute(client, auth_a, op["id"], approved["approval_token"])
    assert done.status_code == 200
    body = done.json()
    assert body["state"] == "succeeded"
    assert body["supplier_confirmation"]["reference"].startswith("CNF-")

    refreshed = (await client.get(f"/v1/trips/{trip['id']}", headers=auth_a)).json()
    assert refreshed["status"] == "booked"

    timeline = (await client.get(f"/v1/trips/{trip['id']}/timeline", headers=auth_a)).json()
    states = [e["state"] for e in timeline["events"] if e.get("state")]
    assert states[:4] == ["proposed", "approved", "executing", "succeeded"]


@pytest.mark.e2e
async def test_failure_path_supplier_timeout_then_reconcile(client, auth_a):
    trip = await plan(client, auth_a)
    op = (await select(client, auth_a, trip["id"], option_by_kind(trip, "hotel", label_contains="Baixa")["id"], key=new_key())).json()
    token = (await approve(client, auth_a, op["id"]))["approval_token"]
    assert (await execute(client, auth_a, op["id"], token)).json()["state"] == "unknown_outcome"
    assert (await client.post(f"/v1/operations/{op['id']}/reconcile", headers=auth_a)).json()["state"] == "succeeded"


@pytest.mark.e2e
async def test_failure_path_supplier_rejection(client, auth_a):
    trip = await plan(client, auth_a)
    op = (await select(client, auth_a, trip["id"], option_by_kind(trip, "hotel", label_contains="sold-out")["id"], key=new_key())).json()
    token = (await approve(client, auth_a, op["id"]))["approval_token"]
    assert (await execute(client, auth_a, op["id"], token)).json()["state"] == "failed"


@pytest.mark.e2e
async def test_failure_path_expired_approval_cannot_book(client, auth_a):
    import uuid
    from datetime import datetime, timedelta

    from app.db.models import Approval
    from app.db.session import get_session_factory
    from sqlalchemy import update

    trip = await plan(client, auth_a)
    op = (await select(client, auth_a, trip["id"], option_by_kind(trip, "rail")["id"], key=new_key())).json()
    token = (await approve(client, auth_a, op["id"]))["approval_token"]
    async with get_session_factory()() as session:
        await session.execute(update(Approval).where(Approval.operation_id == uuid.UUID(op["id"])).values(expires_at=datetime.now(UTC) - timedelta(minutes=1)))
        await session.commit()
    response = await execute(client, auth_a, op["id"], token)
    assert response.status_code == 403 and response.json()["type"].endswith("approval-expired")


@pytest.mark.e2e
async def test_failure_path_missing_constraints_stay_in_planning(client, auth_a):
    response = await client.post("/v1/trips/plan", json={"request_text": "Berlin city break next month"}, headers=auth_a)
    trip = response.json()
    assert trip["status"] == "planning" and trip["options"] == []
    assert {"depart_on", "return_on", "budget"} <= set(trip["brief"]["unknowns"])


@pytest.mark.e2e
async def test_policy_violating_option_cannot_be_selected(client, auth_coord, auth_a):
    _ = auth_a
    trip = await plan(client, auth_coord, text="Trip from Porto to Lisbon from 2027-03-10 to 2027-03-14 budget 1200 EUR for 1 traveler")
    violating = [o for o in trip["options"] if o["policy_status"] == "violation"]
    if not violating:
        pytest.skip("no violating option for this request in the corporate policy")
    response = await select(client, auth_coord, trip["id"], violating[0]["id"], key=new_key())
    assert response.status_code == 403 and response.json()["type"].endswith("policy-violation")


@pytest.mark.e2e
async def test_disruption_workflow_proposes_alternatives_for_approval(client, auth_a, auth_sup):
    trip = await plan(client, auth_a)
    op = (await select(client, auth_a, trip["id"], option_by_kind(trip, "flight", label_contains="Direct")["id"], key=new_key())).json()
    token = (await approve(client, auth_a, op["id"]))["approval_token"]
    await execute(client, auth_a, op["id"], token)
    event = {
        "external_event_id": f"EVT-E2E-{new_key()[-8:]}", "kind": "weather", "supplier": "Met Sandbox Feed",
        "affected_ref": "SL-LIS-100", "severity": "high", "location": "Lisbon",
        "event_time": "2027-03-10T06:00:00Z", "summary": "Storm warning for flight SL-LIS-100",
    }
    event_id = (await client.post("/v1/supplier-events", json=event, headers=auth_sup)).json()["id"]
    proposal = await client.post(f"/v1/trips/{trip['id']}/disruptions/{event_id}/proposals", headers=auth_a)
    assert proposal.status_code == 200, proposal.text
    body = proposal.json()
    assert body["impact"]["affected_segments"] == ["SL-LIS-100"]
    assert len(body["alternatives"]) >= 2
    assert body["operation"]["state"] == "proposed" and body["operation"]["type"] == "rebook"
