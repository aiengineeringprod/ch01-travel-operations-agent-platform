"""Shared identities for MCP tests (fixture personas seeded by app.seed)."""

import uuid

from app.core.auth import Principal, decode_token, issue_dev_token
from app.core.config import Settings, get_settings

TRAVELER_A = uuid.UUID("00000000-0000-4000-8000-0000000000a1")
TRAVELER_B = uuid.UUID("00000000-0000-4000-8000-0000000000b1")
TENANT_A = uuid.UUID("00000000-0000-4000-8000-000000000001")
TENANT_B = uuid.UUID("00000000-0000-4000-8000-000000000002")


def principal_for(actor: uuid.UUID, tenant: uuid.UUID, role: str = "traveler", kind: str = "traveler") -> Principal:
    settings: Settings = get_settings()
    token = issue_dev_token(settings, actor_id=actor, tenant_id=tenant, tenant_kind=kind, role=role, name="mcp-test")
    return decode_token(token, settings)
