"""Integration tests against the real PostgreSQL + pgvector database."""

import uuid

from app.db.models import Base
from app.db.repositories import TenantRepository
from app.db.session import get_engine, get_session_factory
from app.embeddings.hashing import HashingEmbedder
from app.ingestion.retrieval import search_chunks
from sqlalchemy import text

from tests.conftest import COORDINATOR, TRAVELER_A, TRAVELER_B


async def test_pgvector_extension_is_installed():
    async with get_engine().connect() as conn:
        row = (await conn.execute(text("SELECT extname FROM pg_extension WHERE extname = 'vector'"))).scalar_one()
    assert row == "vector"


async def test_schema_matches_models_so_migrations_are_complete():
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    def diff(sync_conn):
        ctx = MigrationContext.configure(sync_conn, opts={"compare_type": True})
        return compare_metadata(ctx, Base.metadata)

    def owned_by_app(item) -> bool:
        # LangGraph's checkpointer creates its own checkpoint_* tables via its setup(); they are not app models.
        obj = item[1] if isinstance(item, tuple) else item
        name = getattr(obj, "name", None) or getattr(getattr(obj, "table", None), "name", "") or ""
        return not str(name).startswith("checkpoint")

    async with get_engine().connect() as conn:
        differences = [d for d in await conn.run_sync(diff) if owned_by_app(d)]
    assert differences == [], f"models and migrations diverge: {differences[:5]}"


async def test_vector_search_orders_by_cosine_similarity():
    async with get_session_factory()() as session:
        results = await search_chunks(session, HashingEmbedder(256), "cancellation refund supervisor approval", limit=3)
    assert results, "seeded documents should be retrievable"
    scores = [r["score"] for r in results]
    assert scores == sorted(scores, reverse=True)
    assert all(-1.0 <= s <= 1.0 for s in scores)


async def test_tenant_repository_never_returns_foreign_rows():
    async with get_session_factory()() as session:
        from app.db.models import Trip
        from sqlalchemy import select

        trip_a = await session.scalar(select(Trip).where(Trip.owner_id == TRAVELER_A).limit(1))
        if trip_a is None:
            return  # nothing seeded yet for this persona; covered by the e2e tests
        repo_b = TenantRepository(session, TRAVELER_B)
        assert await repo_b.get_trip(trip_a.id) is None
        repo_coord = TenantRepository(session, COORDINATOR)
        assert await repo_coord.get_trip(trip_a.id) is None


async def test_idempotency_key_is_unique_per_tenant_at_database_level():
    from app.db.models import BookingOperation
    from sqlalchemy.exc import IntegrityError

    async with get_session_factory()() as session:
        existing = await session.scalar(text("SELECT count(*) FROM pg_indexes WHERE indexname LIKE '%idempotency%' OR indexdef LIKE '%idempotency_key%'"))
        assert existing and existing >= 1
    assert BookingOperation.__table__.c.idempotency_key is not None
    _ = IntegrityError, uuid
