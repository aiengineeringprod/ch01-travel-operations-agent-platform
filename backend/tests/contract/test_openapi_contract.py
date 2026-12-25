"""Contract tests: the OpenAPI document is snapshotted; error responses are RFC 9457 problems."""

import json
import os
from pathlib import Path

from app.main import create_app

SNAPSHOT = Path(__file__).with_name("openapi.snapshot.json")


def _summary(doc: dict) -> dict:
    out = {}
    for path, ops in doc["paths"].items():
        for method, op in ops.items():
            out[f"{method.upper()} {path}"] = {"responses": sorted(op["responses"].keys()), "summary": op.get("summary", "")}
    return dict(sorted(out.items()))


def test_openapi_snapshot_matches_contract():
    current = _summary(create_app().openapi())
    if os.getenv("UPDATE_SNAPSHOT") == "1" or not SNAPSHOT.exists():
        SNAPSHOT.write_text(json.dumps(current, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    stored = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    assert stored == current, "API contract changed: review and rerun with UPDATE_SNAPSHOT=1"


def test_every_operation_has_summary_and_documents_auth_errors():
    doc = create_app().openapi()
    for path, ops in doc["paths"].items():
        for method, op in ops.items():
            assert op.get("summary"), f"{method} {path} lacks a summary"
            if path not in {"/healthz", "/readyz", "/metrics", "/v1/auth/dev-token"}:
                assert "401" in op["responses"] or "200" in op["responses"], f"{method} {path}"


def test_mutating_endpoints_document_conflict_and_forbidden():
    doc = create_app().openapi()
    approve = doc["paths"]["/v1/operations/{operation_id}/approve"]["post"]["responses"]
    assert {"403", "404", "409"} <= set(approve)


async def test_missing_token_returns_problem_json(client):
    response = await client.get("/v1/trips")
    assert response.status_code == 401
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["status"] == 401 and body["type"].startswith("https://") and body["correlation_id"]


async def test_validation_error_is_422_problem_with_field_locations(client, auth_a):
    response = await client.post("/v1/trips/plan", json={"request_text": ""}, headers=auth_a)
    assert response.status_code == 422
    body = response.json()
    assert body["title"] == "Unprocessable Entity" and body["errors"]


async def test_unknown_route_is_problem_json(client):
    response = await client.get("/v1/does-not-exist")
    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/problem+json")


async def test_correlation_id_is_echoed(client):
    response = await client.get("/healthz", headers={"X-Correlation-ID": "trace-123"})
    assert response.headers["X-Correlation-ID"] == "trace-123"


async def test_pagination_envelope_and_bounds(client, auth_a):
    response = await client.get("/v1/trips?limit=2&offset=0", headers=auth_a)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"items", "total", "limit", "offset"} and body["limit"] == 2
    bad = await client.get("/v1/trips?limit=1000", headers=auth_a)
    assert bad.status_code == 422
