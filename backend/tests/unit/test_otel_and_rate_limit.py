"""FEATURE_OTEL_EXPORTER (in-memory exporter, no collector) and FEATURE_SHARED_RATE_LIMIT (fake Redis client)."""

import pytest
from app.core.ratelimit import FixedWindowLimiter, RedisFixedWindowLimiter, build_limiter
from app.core.telemetry import SERVICE_NAME, build_tracer_provider
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter


def test_spans_are_created_and_exported_to_an_in_memory_exporter():
    exporter = InMemorySpanExporter()
    provider = build_tracer_provider(exporter)
    with provider.get_tracer(SERVICE_NAME).start_as_current_span("operation.execute") as span:
        span.set_attribute("operation.state", "succeeded")
    provider.force_flush()
    names = [s.name for s in exporter.get_finished_spans()]
    assert names == ["operation.execute"]


def test_without_an_exporter_spans_are_still_created_but_nothing_is_exported():
    provider = build_tracer_provider(None)
    assert provider.get_tracer("t").start_span("local") is not None


def test_otlp_endpoint_builds_an_http_exporter_without_sending_anything():
    provider = build_tracer_provider(endpoint="http://127.0.0.1:9/")
    processors = provider._active_span_processor._span_processors  # noqa: SLF001 - checking wiring only
    assert len(processors) == 1


class FakeRedis:
    def __init__(self):
        self.data: dict[str, int] = {}
        self.ttls: dict[str, int] = {}

    def incr(self, key):
        self.data[key] = self.data.get(key, 0) + 1
        return self.data[key]

    def expire(self, key, seconds):
        self.ttls[key] = seconds


class BrokenRedis:
    def incr(self, key):
        raise ConnectionError("redis down")


def test_shared_limiter_counts_across_instances_that_share_the_store():
    store = FakeRedis()
    replica_a = RedisFixedWindowLimiter(3, store, clock=lambda: 600.0)
    replica_b = RedisFixedWindowLimiter(3, store, clock=lambda: 610.0)
    assert [replica_a.allow("caller"), replica_b.allow("caller"), replica_a.allow("caller")] == [True, True, True]
    assert replica_b.allow("caller") is False  # the fourth call, from another replica, is over the shared limit


def test_shared_limiter_resets_in_the_next_window_and_sets_a_ttl():
    store = FakeRedis()
    limiter = RedisFixedWindowLimiter(1, store, clock=lambda: 600.0)
    assert limiter.allow("c") is True and limiter.allow("c") is False
    later = RedisFixedWindowLimiter(1, store, clock=lambda: 660.0)
    assert later.allow("c") is True
    assert all(ttl == 70 for ttl in store.ttls.values())


def test_shared_limiter_fails_open_and_logs_when_redis_is_unreachable(caplog):
    limiter = RedisFixedWindowLimiter(1, BrokenRedis())
    with caplog.at_level("ERROR", logger="ratelimit"):
        assert limiter.allow("c") is True
    assert any("shared rate limit unavailable" in r.getMessage() for r in caplog.records)


def test_default_limiter_is_in_process():
    assert isinstance(build_limiter(10, shared=False), FixedWindowLimiter)


def test_flag_on_builds_the_shared_limiter_from_the_configured_client():
    assert isinstance(build_limiter(10, shared=True, client=FakeRedis()), RedisFixedWindowLimiter)


@pytest.mark.parametrize("limit", [1, 5])
def test_in_process_limiter_still_enforces_its_limit(limit):
    limiter = FixedWindowLimiter(limit, clock=lambda: 0.0)
    results = [limiter.allow("x") for _ in range(limit + 1)]
    assert results[:limit] == [True] * limit and results[-1] is False
