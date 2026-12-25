"""MCP test fixtures. Tests run inside the mcp image against the shared PostgreSQL database."""

import os

import pytest

from mcp_server.runtime import _injected_principal, inject_principal
from mcp_server.server import mcp_server
from mcp_server.tests.helpers import TENANT_A, TENANT_B, TRAVELER_A, TRAVELER_B, principal_for


@pytest.fixture
def server():
    return mcp_server


@pytest.fixture
def as_traveler_a():
    token = inject_principal(principal_for(TRAVELER_A, TENANT_A))
    yield
    _injected_principal.reset(token)


@pytest.fixture
def as_traveler_b():
    token = inject_principal(principal_for(TRAVELER_B, TENANT_B))
    yield
    _injected_principal.reset(token)


@pytest.fixture
def api_url():
    return os.getenv("MCP_API_URL", "http://api:8000")
