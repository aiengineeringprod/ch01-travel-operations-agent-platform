"""Structured JSON logs, OpenTelemetry spans and Prometheus metrics."""

from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any

from app.core.errors import correlation_id_var
from app.core.redaction import redact
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SpanExporter
from prometheus_client import Counter, Histogram

SERVICE_NAME = "travel-operations-api"
tracer = trace.get_tracer(SERVICE_NAME)

WORKFLOW_DURATION = Histogram("workflow_duration_seconds", "Trip workflow duration", ["stage"])
AGENT_TRANSITIONS = Counter("agent_transitions_total", "Agent/graph node transitions", ["agent_name"])
TOOL_FAILURES = Counter("tool_failures_total", "Tool invocation failures", ["tool_name", "reason"])
POLICY_DENIALS = Counter("policy_denials_total", "Policy denials", ["action"])
APPROVALS = Counter("approvals_total", "Approval decisions", ["outcome"])
UNKNOWN_OUTCOMES = Counter("unknown_outcomes_total", "Operations that ended with UNKNOWN_OUTCOME")
HTTP_REQUESTS = Counter("http_requests_total", "HTTP requests", ["method", "route", "status"])


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "correlation_id": correlation_id_var.get(),
        }
        extra = getattr(record, "fields", None)
        if extra:
            payload.update(redact(extra))
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level.upper())


def log_event(logger: logging.Logger, message: str, **fields: Any) -> None:
    logger.info(message, extra={"fields": fields})


def build_tracer_provider(exporter: SpanExporter | None = None, *, endpoint: str | None = None) -> TracerProvider:
    """Create the tracer provider. With ``exporter`` (or ``endpoint``) spans are also exported in batches."""
    provider = TracerProvider(resource=Resource.create({"service.name": SERVICE_NAME}))
    if exporter is None and endpoint:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

        exporter = OTLPSpanExporter(endpoint=endpoint.rstrip("/") + "/v1/traces", timeout=3)
    if exporter is not None:
        provider.add_span_processor(BatchSpanProcessor(exporter))
    return provider


def configure_tracing(enabled: bool, *, export_endpoint: str | None = None) -> None:
    """Spans are created when ``enabled``. ``export_endpoint`` (FEATURE_OTEL_EXPORTER ON) adds an OTLP exporter."""
    if not enabled and not export_endpoint:
        return
    trace.set_tracer_provider(build_tracer_provider(endpoint=export_endpoint))
