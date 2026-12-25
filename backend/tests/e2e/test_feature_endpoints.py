"""Feature-gated endpoints and platform guards: docs, metrics, the feature report and the refund path."""

import pytest
from app.api.deps import settings_dep
from app.core.config import get_settings
from app.core.features import FeatureFlags
from app.main import create_app
from httpx import ASGITransport, AsyncClient

from tests.helpers import approve, execute, new_key, plan, select


def compliant_option(trip: dict) -> dict:
    """An option the Acme corporate policy accepts. For this trip that is the rail option; every hotel is a violation."""
    return next(o for o in trip["options"] if o["policy_status"] == "compliant")


def _app_with_env(monkeypatch, **env):
    # The compose stack sets the demo profile (docs and metrics ON). Each test states its own flags explicitly.
    env = {"FEATURE_PUBLIC_API_DOCS": "off", "FEATURE_PUBLIC_METRICS": "off", **env}
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    try:
        return create_app()
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


async def test_feature_report_is_public_and_lists_every_flag_off_by_default(client):
    response = await client.get("/v1/platform/features")
    assert response.status_code == 200
    body = response.json()
    names = {f["name"] for f in body["flags"]}
    assert {"OIDC_JWKS", "RLS", "REFUND_EXECUTION", "PUBLIC_API_DOCS", "PUBLIC_METRICS"} <= names
    assert all(f["default"] is False for f in body["flags"])
    assert "dev-only" not in response.text  # no secret value is ever reported


async def test_docs_and_openapi_are_404_when_the_docs_flag_is_off(monkeypatch):
    app = _app_with_env(monkeypatch)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        assert (await c.get("/docs")).status_code == 404
        assert (await c.get("/openapi.json")).status_code == 404


async def test_docs_and_openapi_are_served_when_the_docs_flag_is_on(monkeypatch):
    app = _app_with_env(monkeypatch, FEATURE_PUBLIC_API_DOCS="on")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        assert (await c.get("/docs")).status_code == 200
        assert (await c.get("/openapi.json")).json()["info"]["title"].startswith("Intelligent Travel")


async def test_metrics_are_404_without_the_flag_or_a_token(monkeypatch):
    app = _app_with_env(monkeypatch, METRICS_TOKEN="x" * 40)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        assert (await c.get("/metrics")).status_code == 404
        assert (await c.get("/metrics", headers={"Authorization": "Bearer wrong"})).status_code == 404


async def test_metrics_are_served_to_the_bearer_metrics_token_when_the_flag_is_off(monkeypatch):
    token = "m" * 40
    app = _app_with_env(monkeypatch, METRICS_TOKEN=token)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        ok = await c.get("/metrics", headers={"Authorization": f"Bearer {token}"})
    assert ok.status_code == 200 and b"http_requests_total" in ok.content


async def test_metrics_are_open_when_the_public_metrics_flag_is_on(monkeypatch):
    app = _app_with_env(monkeypatch, FEATURE_PUBLIC_METRICS="on")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as c:
        assert (await c.get("/metrics")).status_code == 200


async def test_refund_request_is_404_when_the_refund_flag_is_off(client, auth_coord):
    trip = await plan(client, auth_coord)
    op = (await select(client, auth_coord, trip["id"], compliant_option(trip)["id"], key=new_key())).json()
    assert "id" in op, op
    response = await client.post(f"/v1/operations/{op['id']}/refund-request", headers=auth_coord)
    assert response.status_code == 404
    assert "feature-not-enabled" in response.text


@pytest.fixture
def refunds_on(started_app, monkeypatch):
    settings = get_settings().model_copy(update={"features": FeatureFlags.from_env({"FEATURE_REFUND_EXECUTION": "on"})})
    monkeypatch.setattr(started_app.state.orchestrator, "settings", settings)
    started_app.dependency_overrides[settings_dep] = lambda: settings
    yield settings
    started_app.dependency_overrides.pop(settings_dep, None)


@pytest.mark.e2e
async def test_refund_is_proposed_then_approved_by_a_supervisor_then_executed(client, auth_coord, auth_sup, refunds_on):
    trip = await plan(client, auth_coord)
    selected = await select(client, auth_coord, trip["id"], compliant_option(trip)["id"], key=new_key())
    assert selected.status_code in (200, 201), selected.text
    op = selected.json()
    token = (await approve(client, auth_sup, op["id"]))["approval_token"]
    booked = await execute(client, auth_sup, op["id"], token)
    assert booked.json()["state"] == "succeeded", booked.text

    proposed = await client.post(f"/v1/operations/{op['id']}/refund-request", headers=auth_coord)
    assert proposed.status_code == 200, proposed.text
    refund = proposed.json()
    assert refund["type"] == "refund" and refund["state"] == "proposed" and refund["amount_minor"] == op["amount_minor"]

    same = await client.post(f"/v1/operations/{op['id']}/refund-request", headers=auth_coord)
    assert same.json()["id"] == refund["id"], "a repeated refund request returns the same operation"

    approved = await approve(client, auth_sup, refund["id"])
    refunded = await execute(client, auth_sup, refund["id"], approved["approval_token"])
    assert refunded.status_code == 200 and refunded.json()["state"] == "succeeded", refunded.text
    assert refunded.json()["supplier_confirmation"] is None or refunded.json()["supplier_confirmation"]["reference"].startswith("RFD-")

    replay = await execute(client, auth_sup, refund["id"], approved["approval_token"])
    assert replay.status_code == 409, "a refund approval is single use"
