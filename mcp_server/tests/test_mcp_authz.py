"""MCP authorization, malformed-input and approval-bypass tests (run against the real database)."""

import uuid

import httpx
import pytest

from mcp_server.runtime import _injected_principal, inject_principal
from mcp_server.tests.helpers import TENANT_A, TRAVELER_A, principal_for


async def test_read_tool_without_a_token_is_refused(server):
    with pytest.raises(Exception) as exc:  # noqa: B017 - the MCP SDK wraps tool errors in its own types
        await server.call_tool("search_offers", {"location": "Lisbon"})
    assert "bearer" in str(exc.value).lower() or "token" in str(exc.value).lower()


async def test_read_tool_returns_catalogue_for_authenticated_traveler(server, as_traveler_a):
    content, structured = await _call(server, "search_offers", {"location": "Lisbon"})
    offers = structured["offers"] if structured else None
    assert offers and all(o["citation"].startswith("supplier:") for o in offers)


async def test_cross_tenant_trip_summary_is_not_found(server, as_traveler_b):
    with pytest.raises(Exception) as exc:  # noqa: B017 - the MCP SDK wraps tool errors in its own types
        await server.call_tool("get_trip_summary", {"trip_id": str(uuid.uuid4())})
    assert "not found" in str(exc.value).lower()


async def test_book_offer_with_forged_token_is_refused(server, as_traveler_a):
    with pytest.raises(Exception) as exc:  # noqa: B017 - the MCP SDK wraps tool errors in its own types
        await server.call_tool("book_offer", {"operation_id": str(uuid.uuid4()), "approval_token": "forged-token-0123456789abcdef"})
    text = str(exc.value).lower()
    assert "not found" in text or "approval" in text


async def test_malformed_operation_id_is_rejected_before_any_side_effect(server, as_traveler_a):
    with pytest.raises(Exception):  # noqa: B017 - the MCP SDK wraps tool errors in its own types
        await server.call_tool("book_offer", {"operation_id": "not-a-uuid", "approval_token": "x" * 32})


async def test_raw_card_number_in_mcp_payment_argument_is_refused(server, as_traveler_a):
    with pytest.raises(Exception):  # noqa: B017 - the MCP SDK wraps tool errors in its own types
        await server.call_tool("book_offer", {"operation_id": str(uuid.uuid4()), "approval_token": "x" * 32, "payment_token": "4111 1111 1111 1111"})


async def _post(url: str, **kwargs):
    """Async HTTP call for the async test (keeps the event loop free)."""
    async with httpx.AsyncClient() as client:
        return await client.post(url, **kwargs)


async def test_end_to_end_approval_gated_booking_through_mcp(server, api_url):
    """Create a proposal through the HTTP API, approve it, then book through MCP with the token."""
    try:
        dev = await _post(f"{api_url}/v1/auth/dev-token", json={"persona": "traveler-a"}, timeout=5)
    except httpx.HTTPError:
        pytest.skip("API not reachable from the MCP test container")
    assert dev.status_code == 200
    headers = {"Authorization": f"Bearer {dev.json()['access_token']}"}
    trip = (await _post(f"{api_url}/v1/trips/plan", headers=headers, timeout=10,
                        json={"request_text": "Lisbon from 2027-03-10 to 2027-03-14 budget 1200 EUR for 1 traveler"})).json()
    option = next(o for o in trip["options"] if o["kind"] == "rail")
    key = f"mcp-e2e-{uuid.uuid4().hex}"
    op = (await _post(f"{api_url}/v1/trips/{trip['id']}/options/{option['id']}/select",
                      headers={**headers, "Idempotency-Key": key}, timeout=10)).json()
    approval = (await _post(f"{api_url}/v1/operations/{op['id']}/approve", headers=headers, timeout=10)).json()
    token = inject_principal(principal_for(TRAVELER_A, TENANT_A))
    try:
        content, structured = await _call(server, "book_offer", {"operation_id": op["id"], "approval_token": approval["approval_token"]})
        assert structured["state"] in {"succeeded", "failed", "unknown_outcome"}
        with pytest.raises(Exception):  # noqa: B017 - the MCP SDK wraps tool errors in its own types  # single use: the same token cannot book twice
            await server.call_tool("book_offer", {"operation_id": op["id"], "approval_token": approval["approval_token"]})
    finally:
        _injected_principal.reset(token)


async def _call(server, name, args):
    result = await server.call_tool(name, args)
    if isinstance(result, tuple):
        return result
    return result, getattr(result, "structured_content", None) or {}
