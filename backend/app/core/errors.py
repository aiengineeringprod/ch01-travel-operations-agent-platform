"""RFC 9457 problem details used for every non-2xx response."""

from __future__ import annotations

from contextvars import ContextVar
from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse

PROBLEM_BASE = "https://travel-ops.example/problems/"
correlation_id_var: ContextVar[str] = ContextVar("correlation_id", default="-")


class AppError(Exception):
    def __init__(self, status: int, title: str, slug: str, detail: str, extra: dict[str, Any] | None = None):
        super().__init__(detail)
        self.status = status
        self.title = title
        self.slug = slug
        self.detail = detail
        self.extra = extra or {}


def problem_body(status: int, title: str, slug: str, detail: str, **extra: Any) -> dict[str, Any]:
    return {
        "type": PROBLEM_BASE + slug,
        "title": title,
        "status": status,
        "detail": detail,
        "correlation_id": correlation_id_var.get(),
        **extra,
    }


def problem_response(status: int, title: str, slug: str, detail: str, **extra: Any) -> JSONResponse:
    return JSONResponse(
        problem_body(status, title, slug, detail, **extra),
        status_code=status,
        media_type="application/problem+json",
    )


async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
    return problem_response(exc.status, exc.title, exc.slug, exc.detail, **exc.extra)
