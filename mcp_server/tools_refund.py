"""MCP refund tool (sandbox). Requires FEATURE_REFUND_EXECUTION=on and a supervisor's single-use approval token."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import Context, FastMCP

from mcp_server.runtime import call_tool, principal_from_context


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name="refund_booking",
        description="Refund a succeeded sandbox booking. Mutation: requires FEATURE_REFUND_EXECUTION and the single-use approval_token a supervisor issued for this refund operation.",
        annotations={"readOnlyHint": False, "destructiveHint": True, "idempotentHint": True},
    )
    async def refund_booking(operation_id: str, approval_token: str, ctx: Context | None = None) -> dict[str, Any]:
        return await call_tool("refund_booking", {"operation_id": operation_id, "approval_token": approval_token}, principal_from_context(ctx))
