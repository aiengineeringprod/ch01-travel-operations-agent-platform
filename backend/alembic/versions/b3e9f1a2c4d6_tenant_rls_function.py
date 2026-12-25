"""Tenant row-level security: install the idempotent apply function (policies are enabled only at runtime).

Revision ID: b3e9f1a2c4d6
Revises: ceb42518c7d3
Create Date: 2026-12-25

The migration does not turn RLS on. ``app_apply_tenant_rls()`` is run at API startup only when
FEATURE_RLS=on. Each call is idempotent: it re-enables RLS, forces it for the table owner and
recreates the ``tenant_isolation`` policy on every table that has a ``tenant_id`` column. The policy
compares ``tenant_id`` with ``current_setting('app.tenant_id')``; when that setting is unset the
comparison is NULL, so no rows are visible (fail closed).
"""
from typing import Sequence, Union

from alembic import op

revision: str = "b3e9f1a2c4d6"
down_revision: Union[str, None] = "ceb42518c7d3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

APPLY_FUNCTION = """
CREATE OR REPLACE FUNCTION app_apply_tenant_rls() RETURNS integer
LANGUAGE plpgsql AS $fn$
DECLARE
    t record;
    n integer := 0;
BEGIN
    FOR t IN
        SELECT c.table_name
        FROM information_schema.columns c
        WHERE c.table_schema = 'public' AND c.column_name = 'tenant_id' AND c.table_name <> 'tenants'
    LOOP
        EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t.table_name);
        EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t.table_name);
        EXECUTE format('DROP POLICY IF EXISTS tenant_isolation ON %I', t.table_name);
        EXECUTE format(
            $p$CREATE POLICY tenant_isolation ON %I
                USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
                WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)$p$,
            t.table_name
        );
        n := n + 1;
    END LOOP;
    RETURN n;
END
$fn$
"""


def upgrade() -> None:
    op.execute(APPLY_FUNCTION)


def downgrade() -> None:
    op.execute("DROP FUNCTION IF EXISTS app_apply_tenant_rls()")
