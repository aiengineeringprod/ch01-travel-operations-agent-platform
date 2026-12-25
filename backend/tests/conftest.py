"""Shared fixtures. Integration-style tests use the real PostgreSQL+pgvector database from DATABASE_URL."""

from __future__ import annotations

import os
import uuid

import httpx
import pytest

os.environ.setdefault("APP_ENV", "test")

from app.core.config import get_settings  # noqa: E402

TRAVELER_A = uuid.UUID("00000000-0000-4000-8000-0000000000a1")
TRAVELER_B = uuid.UUID("00000000-0000-4000-8000-0000000000b1")
COORDINATOR = uuid.UUID("00000000-0000-4000-8000-0000000000c1")
SUPERVISOR = uuid.UUID("00000000-0000-4000-8000-0000000000d1")
PERSONA_BY_ID = {
    TRAVELER_A: "traveler-a",
    TRAVELER_B: "traveler-b",
    COORDINATOR: "coordinator-acme",
    SUPERVISOR: "supervisor-acme",
}


@pytest.fixture(scope="session")
def app():
    from app.main import create_app

    return create_app()


@pytest.fixture(scope="session")
async def started_app(app):
    """Run the application lifespan once: engine, LangGraph checkpointer, orchestrator, limiter."""
    async with app.router.lifespan_context(app):
        yield app


@pytest.fixture(scope="session")
async def client(started_app):
    transport = httpx.ASGITransport(app=started_app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture(scope="session")
def settings():
    return get_settings()


async def login(client: httpx.AsyncClient, actor: uuid.UUID) -> dict[str, str]:
    response = await client.post("/v1/auth/dev-token", json={"persona": PERSONA_BY_ID[actor]})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
async def auth_a(client):
    return await login(client, TRAVELER_A)


@pytest.fixture
async def auth_b(client):
    return await login(client, TRAVELER_B)


@pytest.fixture
async def auth_coord(client):
    return await login(client, COORDINATOR)


@pytest.fixture
async def auth_sup(client):
    return await login(client, SUPERVISOR)
