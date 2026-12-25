"""MCP contract tests: the tool surface is allowlisted, typed, annotated, and approval-gated."""

import pytest

EXPECTED = {"search_offers", "get_trip_summary", "search_knowledge", "book_offer", "cancel_booking", "refund_booking"}
MUTATIONS = {"book_offer", "cancel_booking", "refund_booking"}  # refund_booking exists only as a tool; FEATURE_REFUND_EXECUTION gates execution


async def test_exactly_the_allowlisted_tools_are_exposed(server):
    tools = await server.list_tools()
    assert {t.name for t in tools} == EXPECTED


async def test_every_tool_declares_an_object_input_schema_with_descriptions(server):
    for tool in await server.list_tools():
        schema = tool.inputSchema
        assert schema["type"] == "object" and schema.get("properties") is not None, tool.name
        assert tool.description and len(tool.description) > 40, tool.name


async def test_mutation_tools_require_an_approval_token_in_their_schema(server):
    tools = {t.name: t for t in await server.list_tools()}
    for name in MUTATIONS:
        schema = tools[name].inputSchema
        assert "approval_token" in schema["required"], name
        assert tools[name].annotations.readOnlyHint is False, name
        assert tools[name].annotations.destructiveHint is True, name


async def test_read_tools_are_annotated_read_only(server):
    tools = {t.name: t for t in await server.list_tools()}
    for name in EXPECTED - MUTATIONS:
        assert tools[name].annotations.readOnlyHint is True, name


async def test_payment_argument_is_optional_and_not_required_for_booking(server):
    tools = {t.name: t for t in await server.list_tools()}
    schema = tools["book_offer"].inputSchema
    assert "payment_token" in schema["properties"] and "payment_token" not in schema["required"]


async def test_health_route_is_registered(server):
    paths = {getattr(r, "path", None) for r in server._custom_starlette_routes}  # noqa: SLF001
    assert "/healthz" in paths


@pytest.mark.parametrize("name", sorted(MUTATIONS))
async def test_mutation_without_required_token_is_rejected_as_malformed(server, as_traveler_a, name):
    with pytest.raises(Exception):  # noqa: B017 - the MCP SDK wraps tool errors in its own types
        await server.call_tool(name, {"operation_id": "00000000-0000-4000-8000-000000000999"})
