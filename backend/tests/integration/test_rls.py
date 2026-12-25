"""FEATURE_RLS against the real PostgreSQL. Superusers bypass RLS, so the probe runs as a non-superuser role
(SET LOCAL ROLE), which is how the production app role must be configured."""

import uuid

import pytest
from app.db.rls import TENANT_SESSION_KEY, apply_tenant_rls, assert_rls_can_apply, install_tenant_binding
from app.db.session import get_engine, get_session_factory
from sqlalchemy import text

TENANT_A = uuid.UUID("00000000-0000-4000-8000-000000000001")
TENANT_ACME = uuid.UUID("00000000-0000-4000-8000-000000000003")
PROBE_ROLE = "rls_probe_app"


@pytest.fixture(scope="module", autouse=True)
async def rls_enabled():
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.execute(text(
            f"DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{PROBE_ROLE}') THEN "
            f"CREATE ROLE {PROBE_ROLE} NOLOGIN NOBYPASSRLS; END IF; END $$"
        ))
        await conn.execute(text(f"GRANT USAGE ON SCHEMA public TO {PROBE_ROLE}"))
        await conn.execute(text(f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {PROBE_ROLE}"))
    await apply_tenant_rls(engine)
    install_tenant_binding()
    yield


async def _count_trips(conn, tenant: uuid.UUID | None) -> int:
    async with conn.begin():
        await conn.execute(text(f"SET LOCAL ROLE {PROBE_ROLE}"))
        if tenant is not None:
            await conn.execute(text("SELECT set_config('app.tenant_id', :t, true)"), {"t": str(tenant)})
        return int((await conn.execute(text("SELECT count(*) FROM trips"))).scalar_one())


async def test_superuser_connection_is_refused_when_rls_is_on():
    with pytest.raises(RuntimeError, match="superuser or has BYPASSRLS"):
        await assert_rls_can_apply(get_engine())


async def test_apply_is_idempotent_and_covers_every_tenant_table():
    engine = get_engine()
    async with engine.connect() as conn:
        expected = int((await conn.execute(text(
            "SELECT count(*) FROM information_schema.columns WHERE table_schema = 'public' "
            "AND column_name = 'tenant_id' AND table_name <> 'tenants'"
        ))).scalar_one())
    first = await apply_tenant_rls(engine)
    second = await apply_tenant_rls(engine)
    assert first == second == expected and expected > 0
    async with engine.connect() as conn:
        forced = (await conn.execute(text(
            "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' AND c.relrowsecurity AND c.relforcerowsecurity AND c.relname = 'trips'"
        ))).scalar_one()
    assert forced == 1


async def test_query_without_the_tenant_setting_returns_no_rows():
    async with get_engine().connect() as conn:
        assert await _count_trips(conn, None) == 0


async def test_cross_tenant_reads_return_no_rows_and_each_tenant_sees_only_its_own():
    engine = get_engine()
    async with engine.connect() as conn:
        seen_a = await _count_trips(conn, TENANT_A)
        seen_acme = await _count_trips(conn, TENANT_ACME)
    async with engine.connect() as conn:
        total_a = int((await conn.execute(text("SELECT count(*) FROM trips WHERE tenant_id = :t"), {"t": str(TENANT_A)})).scalar_one())
        total_acme = int((await conn.execute(text("SELECT count(*) FROM trips WHERE tenant_id = :t"), {"t": str(TENANT_ACME)})).scalar_one())
    assert total_a > 0 and total_acme > 0, "the probe needs trips in both tenants"
    assert seen_a == total_a
    assert seen_acme == total_acme


async def test_repository_session_binds_the_tenant_to_every_transaction():
    factory = get_session_factory()
    async with factory() as session:
        session.info[TENANT_SESSION_KEY] = TENANT_A
        await session.execute(text(f"SET LOCAL ROLE {PROBE_ROLE}"))
        first = (await session.execute(text("SELECT DISTINCT tenant_id FROM trips"))).scalars().all()
        await session.commit()
        # A new transaction on the same session must be bound again: the binding is per transaction.
        await session.execute(text(f"SET LOCAL ROLE {PROBE_ROLE}"))
        second = (await session.execute(text("SELECT DISTINCT tenant_id FROM trips"))).scalars().all()
    assert first and second, "the probe must see Traveler A's trips in both transactions"
    assert {str(t) for t in first} == {str(TENANT_A)}
    assert {str(t) for t in second} == {str(TENANT_A)}
