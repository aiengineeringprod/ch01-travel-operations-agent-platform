"""Security tests: tenant isolation, role authorization, token handling, and data leakage."""

import uuid

from app.core.auth import issue_dev_token
from app.core.config import Settings

from tests.conftest import TRAVELER_A, TRAVELER_B
from tests.helpers import option_by_kind, plan, select


async def test_traveler_b_cannot_read_traveler_a_trip(client, auth_a, auth_b):
    trip = await plan(client, auth_a)
    assert (await client.get(f"/v1/trips/{trip['id']}", headers=auth_b)).status_code == 404
    assert (await client.get(f"/v1/trips/{trip['id']}/timeline", headers=auth_b)).status_code == 404


async def test_traveler_b_cannot_select_on_traveler_a_trip(client, auth_a, auth_b):
    trip = await plan(client, auth_a)
    option = option_by_kind(trip, "flight")
    response = await select(client, auth_b, trip["id"], option["id"])
    assert response.status_code == 404


async def test_corporate_coordinator_cannot_see_traveler_trip_outside_tenant(client, auth_a, auth_coord):
    trip = await plan(client, auth_a)
    assert (await client.get(f"/v1/trips/{trip['id']}", headers=auth_coord)).status_code == 404


async def test_operation_of_another_tenant_is_not_found(client, auth_a, auth_b):
    trip = await plan(client, auth_a)
    op = (await select(client, auth_a, trip["id"], option_by_kind(trip, "hotel", label_contains="Alfama")["id"])).json()
    assert (await client.get(f"/v1/operations/{op['id']}", headers=auth_b)).status_code == 404
    assert (await client.post(f"/v1/operations/{op['id']}/approve", headers=auth_b)).status_code == 404


async def test_supervisor_cannot_create_trip_requests(client, auth_sup):
    response = await client.post("/v1/trips/plan", json={"request_text": "Lisbon 2027-03-10 to 2027-03-14 budget 500 EUR"}, headers=auth_sup)
    assert response.status_code == 403 and response.json()["type"].endswith("policy-denied")


async def test_only_supervisors_ingest_supplier_events_or_read_audit(client, auth_a, auth_coord, auth_sup):
    event = {
        "external_event_id": f"EVT-{uuid.uuid4().hex[:8]}", "kind": "delay", "supplier": "SkyLine Sandbox",
        "affected_ref": "SL-LIS-100", "severity": "low", "location": "Lisbon",
        "event_time": "2027-01-01T10:00:00Z", "summary": "Delay notice for test",
    }
    assert (await client.post("/v1/supplier-events", json=event, headers=auth_coord)).status_code == 403
    assert (await client.post("/v1/supplier-events", json=event, headers=auth_sup)).status_code in (200, 201)
    assert (await client.get("/v1/audit", headers=auth_a)).status_code == 403
    assert (await client.get("/v1/audit", headers=auth_sup)).status_code == 200


async def test_production_token_endpoint_is_disabled(client):
    # The dev token endpoint must be unreachable when APP_ENV=production (checked against the settings object).
    prod = Settings(app_env="production", auth_mode="oidc", oidc_issuer="https://idp", oidc_jwks_url="https://idp/jwks")
    assert prod.dev_tokens_enabled is False


async def test_dev_issuer_tokens_are_refused_when_production(client, auth_a):
    from app.core.auth import decode_token
    from app.core.errors import AppError

    token = auth_a["Authorization"].split(" ", 1)[1]
    prod = Settings(app_env="production", auth_mode="oidc", oidc_issuer="https://idp", oidc_jwks_url="https://idp/jwks")
    try:
        decode_token(token, prod)
    except AppError as exc:
        assert exc.slug in {"dev-issuer-refused", "untrusted-issuer"}
    else:
        raise AssertionError("dev token accepted in production")


async def test_tokens_for_unknown_persona_are_rejected_by_schema(client):
    response = await client.post("/v1/auth/dev-token", json={"persona": "root"})
    assert response.status_code == 422


async def test_forged_token_signed_with_other_secret_is_rejected(client):
    other = Settings(app_env="test", auth_mode="dev", jwt_secret="attacker-secret-0123456789abcdef-x", jwt_audience="travel-ops-api")
    token = issue_dev_token(other, actor_id=TRAVELER_A, tenant_id=TRAVELER_B, tenant_kind="traveler", role="supervisor", name="forged")
    response = await client.get("/v1/trips", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


async def test_malformed_bearer_token_cannot_be_escalated(client):
    response = await client.get("/v1/me", headers={"Authorization": "Bearer abc.def.ghi"})
    assert response.status_code == 401
