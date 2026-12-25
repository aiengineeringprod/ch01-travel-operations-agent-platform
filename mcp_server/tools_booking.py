"""MCP mutation tools. Both require an approval token bound to the exact operation (single use)."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import Context, FastMCP

from mcp_server.runtime import call_tool, principal_from_context


def register(mcp: FastMCP) -> None:
    @mcp.tool(
        name="book_offer",
        description="Book a selected offer in the sandbox. Mutation: requires the single-use approval_token issued for this operation. Payment must be a tokenized sandbox reference; raw card numbers are refused.",
        annotations={"readOnlyHint": False, "destructiveHint": True, "idempotentHint": True},
    )
    async def book_offer(operation_id: str, approval_token: str, payment_token: str | None = None, ctx: Context | None = None) -> dict[str, Any]:
        args: dict[str, Any] = {"operation_id": operation_id, "approval_token": approval_token}
        if payment_token:
            args["payment_token"] = payment_token
        return await call_tool("book_offer", args, principal_from_context(ctx))

    @mcp.tool(
        name="cancel_booking",
        description="Cancel a confirmed sandbox booking. Mutation: requires the single-use approval_token issued for the cancellation operation.",
        annotations={"readOnlyHint": False, "destructiveHint": True, "idempotentHint": True},
    )
    async def cancel_booking(operation_id: str, approval_token: str, ctx: Context | None = None) -> dict[str, Any]:
        return await call_tool("cancel_booking", {"operation_id": operation_id, "approval_token": approval_token}, principal_from_context(ctx))
