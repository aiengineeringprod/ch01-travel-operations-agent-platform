"""FastAPI application factory: routers, problem responses, correlation IDs, rate limiting, health and metrics."""

from __future__ import annotations

import hashlib
import hmac
import logging
import uuid
from contextlib import asynccontextmanager

from app.api import auth_routes, governance, operations, platform, supplier_events, trips
from app.core.config import get_settings
from app.core.errors import AppError, app_error_handler, correlation_id_var, problem_response
from app.core.ratelimit import build_limiter
from app.core.telemetry import HTTP_REQUESTS, configure_logging, configure_tracing
from app.db.rls import apply_tenant_rls, assert_rls_can_apply, install_tenant_binding
from app.db.session import get_engine, get_session_factory
from app.domain.schemas import ProblemDetail
from app.embeddings.factory import get_embedder
from app.llm.client import get_llm_client
from app.tools import load_all
from app.workflows.orchestrator import TripOrchestrator
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.openapi.docs import get_swagger_ui_html
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("api")
MUTATING = {"POST", "PUT", "PATCH", "DELETE"}

TAGS = [
    {"name": "auth", "description": "Demo dev tokens (refused in production) and caller identity."},
    {"name": "trips", "description": "Trip requests, options, selection and timeline."},
    {"name": "operations", "description": "Booking operations, single-use approvals, execution, reconciliation, cancellation."},
    {"name": "disruptions", "description": "Supplier and weather events and re-accommodation proposals."},
    {"name": "governance", "description": "Audit, ingestion runs, knowledge search and metrics."},
    {"name": "platform", "description": "Health, Prometheus metrics and feature flag states."},
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    settings.validate_for_startup()
    configure_logging(settings.log_level)
    export = settings.otel_exporter_otlp_endpoint if settings.features.on("OTEL_EXPORTER") else None
    configure_tracing(settings.otel_enabled, export_endpoint=export)
    load_all()
    if settings.features.on("RLS"):
        engine = get_engine()
        await assert_rls_can_apply(engine)
        tables = await apply_tenant_rls(engine)
        install_tenant_binding()
        logger.info("tenant row-level security applied", extra={"fields": {"tables": tables}})
    session_factory = get_session_factory()
    llm = get_llm_client(settings)
    embedder = get_embedder(settings)
    app.state.orchestrator = await TripOrchestrator.create(settings, session_factory, llm, embedder)
    app.state.limiter = build_limiter(
        settings.rate_limit_per_minute, shared=settings.features.on("SHARED_RATE_LIMIT"), redis_url=settings.redis_url
    )
    logger.info("api started", extra={"fields": {"env": settings.app_env, "auth_mode": settings.auth_mode, "features": settings.features.enabled_names}})
    yield
    await app.state.orchestrator.close()


def create_app() -> FastAPI:
    settings = get_settings()
    docs_on = settings.features.on("PUBLIC_API_DOCS")
    app = FastAPI(
        title="Intelligent Travel Operations Platform API",
        version="1.0.0",
        summary="Multi-agent travel operations: trip planning, policy checks, approval-gated bookings and disruption handling.",
        description=(
            "REST API for the Chapter 01 companion project. Authentication: bearer JWT. In demo mode, "
            "POST /v1/auth/dev-token issues tokens for fixture personas. Errors use application/problem+json (RFC 9457). "
            "Mutations accept an Idempotency-Key header where noted. Every response carries X-Correlation-ID."
        ),
        openapi_tags=TAGS,
        lifespan=lifespan,
        docs_url=None,  # served below with a relative OpenAPI URL so it works behind the /api proxy
        redoc_url=None,
        openapi_url="/openapi.json" if docs_on else None,  # FEATURE_PUBLIC_API_DOCS; 404 otherwise
    )
    app.include_router(auth_routes.router)
    app.include_router(platform.router)
    app.include_router(trips.router)
    app.include_router(operations.router)
    app.include_router(supplier_events.router)
    app.include_router(governance.router)
    app.add_exception_handler(AppError, app_error_handler)

    @app.exception_handler(RequestValidationError)
    async def validation_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [{"loc": [str(p) for p in e["loc"]], "msg": e["msg"], "type": e["type"]} for e in exc.errors()]
        return problem_response(422, "Unprocessable Entity", "validation-failed", "The request failed validation.", errors=errors)

    @app.exception_handler(StarletteHTTPException)
    async def http_handler(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        title = "Not Found" if exc.status_code == 404 else "Request Error"
        return problem_response(exc.status_code, title, f"http-{exc.status_code}", str(exc.detail))

    @app.middleware("http")
    async def correlation_and_limits(request: Request, call_next):
        cid = request.headers.get("x-correlation-id") or str(uuid.uuid4())
        token = correlation_id_var.set(cid)
        try:
            if request.method in MUTATING:
                limiter = getattr(app.state, "limiter", None)
                caller = (request.client.host if request.client else "-") + hashlib.sha256(request.headers.get("authorization", "").encode()).hexdigest()[:12]
                if limiter is not None and not limiter.allow(caller):
                    response = problem_response(429, "Too Many Requests", "rate-limited", "Too many mutating requests; retry later.")
                    response.headers["Retry-After"] = "60"
                else:
                    response = await call_next(request)
            else:
                response = await call_next(request)
            route = request.scope.get("route")
            HTTP_REQUESTS.labels(request.method, getattr(route, "path", "unmatched"), str(response.status_code)).inc()
            response.headers["X-Correlation-ID"] = cid
            return response
        finally:
            correlation_id_var.reset(token)

    if docs_on:
        @app.get("/docs", tags=["platform"], include_in_schema=False)
        async def swagger_ui() -> Response:
            # Relative URL: /docs loads /openapi.json, and the web proxy's /api/docs loads /api/openapi.json.
            return get_swagger_ui_html(openapi_url="openapi.json", title="Travel Operations API - Swagger UI")

    @app.get("/healthz", tags=["platform"], summary="Liveness probe")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz", tags=["platform"], summary="Readiness probe (checks PostgreSQL)", responses={503: {"description": "Database unavailable"}})
    async def readyz() -> Response:
        try:
            async with get_engine().connect() as conn:
                await conn.execute(text("SELECT 1"))
        except Exception as exc:  # noqa: BLE001 - readiness must never crash the process
            logger.error("readiness check failed", extra={"fields": {"error": type(exc).__name__}})
            return problem_response(503, "Service Unavailable", "database-unavailable", "PostgreSQL is not reachable.")
        return JSONResponse({"status": "ready", "database": "ok"})

    @app.get(
        "/metrics",
        tags=["platform"],
        summary="Prometheus metrics (FEATURE_PUBLIC_METRICS, or METRICS_TOKEN as bearer; otherwise 404)",
        responses={404: {"model": ProblemDetail}},
    )
    async def metrics(request: Request) -> Response:
        if not settings.features.on("PUBLIC_METRICS"):
            presented = request.headers.get("authorization", "")
            expected = f"Bearer {settings.metrics_token}" if settings.metrics_token else None
            if expected is None or not hmac.compare_digest(presented.encode(), expected.encode()):
                return problem_response(404, "Not Found", "http-404", "Not found.")
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app


app = create_app()
