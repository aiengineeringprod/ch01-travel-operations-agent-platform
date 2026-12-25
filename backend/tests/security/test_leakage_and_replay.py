"""Data leakage and replay tests."""

import json
import logging

from app.core.redaction import redact
from app.core.telemetry import JsonFormatter

from tests.helpers import new_key, option_by_kind, plan, select


def test_log_formatter_redacts_sensitive_fields():
    record = logging.LogRecord("x", logging.INFO, __file__, 1, "event", None, None)
    record.fields = {"password": "pw", "card": "4111 1111 1111 1111", "offer": "LIS-FLT-001"}
    payload = json.loads(JsonFormatter().format(record))
    assert payload["password"] == "[REDACTED]" and payload["card"] == "[REDACTED]" and payload["offer"] == "LIS-FLT-001"


def test_audit_details_are_redacted_before_storage():
    assert "hunter2" not in json.dumps(redact({"authorization": "Bearer hunter2"}))


async def test_card_number_in_payment_field_is_refused_without_consuming_approval(client, auth_a):
    from tests.helpers import approve, execute, new_key

    trip = await plan(client, auth_a)
    option = option_by_kind(trip, "hotel", label_contains="Alfama")
    op = (await select(client, auth_a, trip["id"], option["id"], key=new_key())).json()
    token = (await approve(client, auth_a, op["id"]))["approval_token"]
    refused = await client.post(
        f"/v1/operations/{op['id']}/execute", headers=auth_a,
        json={"approval_token": token, "payment_token": "4111 1111 1111 1111"},
    )
    assert refused.status_code == 422 and refused.json()["type"].endswith("payment-data-refused")
    # The refusal happens before the approval is consumed, so a tokenized retry still works once.
    ok = await execute(client, auth_a, op["id"], token)
    assert ok.status_code == 200 and ok.json()["state"] in {"succeeded", "failed", "unknown_outcome"}


async def test_replayed_selection_with_same_key_returns_same_operation(client, auth_a):
    trip = await plan(client, auth_a)
    option = option_by_kind(trip, "hotel", label_contains="Alfama")
    key = new_key()
    first = await select(client, auth_a, trip["id"], option["id"], key=key)
    second = await select(client, auth_a, trip["id"], option["id"], key=key)
    assert first.status_code == 201 and second.status_code == 200
    assert first.json()["id"] == second.json()["id"]


async def test_same_key_for_a_different_option_is_a_conflict(client, auth_a):
    trip = await plan(client, auth_a)
    hotel = option_by_kind(trip, "hotel", label_contains="Alfama")
    rail = option_by_kind(trip, "rail")
    key = new_key()
    assert (await select(client, auth_a, trip["id"], hotel["id"], key=key)).status_code == 201
    response = await select(client, auth_a, trip["id"], rail["id"], key=key)
    assert response.status_code == 409
