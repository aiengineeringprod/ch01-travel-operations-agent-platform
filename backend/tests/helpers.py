"""Small helpers that drive the public API the same way the UI does."""

from __future__ import annotations

import uuid

import httpx

PRIMARY_REQUEST = "Trip from Porto to Lisbon from 2027-03-10 to 2027-03-14 budget 1200 EUR for 1 traveler"


async def plan(client: httpx.AsyncClient, headers: dict[str, str], text: str = PRIMARY_REQUEST) -> dict:
    response = await client.post("/v1/trips/plan", json={"request_text": text}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def option_by_kind(trip: dict, kind: str, *, label_contains: str | None = None) -> dict:
    for option in trip["options"]:
        if option["kind"] == kind and (label_contains is None or label_contains in option["label"]):
            return option
    raise AssertionError(f"no {kind} option {label_contains or ''} in trip")


async def select(client: httpx.AsyncClient, headers: dict[str, str], trip_id: str, option_id: str, key: str | None = None) -> httpx.Response:
    extra = {"Idempotency-Key": key} if key else {}
    return await client.post(f"/v1/trips/{trip_id}/options/{option_id}/select", headers={**headers, **extra})


async def approve(client: httpx.AsyncClient, headers: dict[str, str], operation_id: str) -> dict:
    response = await client.post(f"/v1/operations/{operation_id}/approve", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


async def execute(client: httpx.AsyncClient, headers: dict[str, str], operation_id: str, token: str) -> httpx.Response:
    return await client.post(f"/v1/operations/{operation_id}/execute", headers=headers, json={"approval_token": token})


def new_key() -> str:
    return f"key-{uuid.uuid4()}"
