"""PostgreSQL row-level security for tenant-scoped tables (FEATURE_RLS).

* ``apply_tenant_rls`` runs the idempotent SQL function installed by migration ``b3e9f1a2c4d6``.
* ``install_tenant_binding`` makes every new transaction run ``set_config('app.tenant_id', ..., true)``
  (the same effect as ``SET LOCAL``) with the tenant recorded in ``session.info["tenant_id"]``. The
  tenant is set by ``TenantRepository``. A transaction with no tenant sees no tenant rows.
* ``assert_rls_can_apply`` refuses to start when the connected role is a superuser or has BYPASSRLS,
  because those roles ignore row-level policies even when FORCE is set.
"""

from __future__ import annotations

from sqlalchemy import event, text
from sqlalchemy.ext.asyncio import AsyncEngine
from sqlalchemy.orm import Session

TENANT_SESSION_KEY = "tenant_id"
TENANT_SETTING = "app.tenant_id"
_installed = False


def _bind_tenant(session, transaction, connection) -> None:  # noqa: ARG001 - SQLAlchemy event signature
    tenant = session.info.get(TENANT_SESSION_KEY)
    if tenant is not None:
        connection.execute(text("SELECT set_config(:name, :value, true)"), {"name": TENANT_SETTING, "value": str(tenant)})


def install_tenant_binding() -> None:
    """Register the per-transaction tenant binding once per process."""
    global _installed
    if not _installed:
        event.listen(Session, "after_begin", _bind_tenant)
        _installed = True


async def assert_rls_can_apply(engine: AsyncEngine) -> None:
    async with engine.connect() as conn:
        row = (await conn.execute(text("SELECT rolsuper OR rolbypassrls FROM pg_roles WHERE rolname = current_user"))).one()
    if row[0]:
        raise RuntimeError(
            "FEATURE_RLS is ON but the database role is a superuser or has BYPASSRLS; "
            "connect the API as a non-superuser role without BYPASSRLS"
        )


async def apply_tenant_rls(engine: AsyncEngine) -> int:
    """Enable and force RLS with the tenant policy on every tenant-scoped table. Returns the table count."""
    async with engine.begin() as conn:
        return int((await conn.execute(text("SELECT app_apply_tenant_rls()"))).scalar_one())
