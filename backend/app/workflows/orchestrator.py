"""Orchestrator service: owns the LangGraph graph, its PostgreSQL checkpointer and run contexts."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from app.core.auth import Principal
from app.core.config import Settings
from app.services.context import RunContext
from app.workflows.trip_graph import RUN_CONTEXTS, build_graph
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.types import Command
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker


def _pg_conninfo(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://").replace("postgresql+asyncpg://", "postgresql://")


@dataclass
class TripOrchestrator:
    graph: Any
    pool: AsyncConnectionPool
    session_factory: async_sessionmaker[AsyncSession]
    settings: Settings
    llm: Any
    embedder: Any

    @classmethod
    async def create(cls, settings: Settings, session_factory, llm, embedder) -> TripOrchestrator:
        pool = AsyncConnectionPool(
            conninfo=_pg_conninfo(settings.database_url),
            max_size=5,
            open=False,
            kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row},
        )
        await pool.open()
        saver = AsyncPostgresSaver(pool)
        await saver.setup()
        return cls(graph=build_graph(saver), pool=pool, session_factory=session_factory, settings=settings, llm=llm, embedder=embedder)

    async def close(self) -> None:
        await self.pool.close()

    def _ctx(self, principal: Principal) -> RunContext:
        return RunContext(session_factory=self.session_factory, settings=self.settings, principal=principal, llm=self.llm, embedder=self.embedder)

    def _config(self, trip_id: uuid.UUID, principal: Principal) -> dict[str, Any]:
        thread = f"trip:{trip_id}"
        RUN_CONTEXTS[thread] = self._ctx(principal)
        return {"configurable": {"thread_id": thread}}

    async def start(self, principal: Principal, trip_id: uuid.UUID) -> dict[str, Any]:
        return await self.graph.ainvoke({"trip_id": str(trip_id)}, self._config(trip_id, principal))

    async def resume_selection(self, principal: Principal, trip_id: uuid.UUID, option_id: uuid.UUID, idempotency_key: str) -> dict[str, Any]:
        payload = {"option_id": str(option_id), "idempotency_key": idempotency_key}
        return await self.graph.ainvoke(Command(resume=payload), self._config(trip_id, principal))

    async def resume_approval(self, principal: Principal, trip_id: uuid.UUID, approval_id: uuid.UUID, *, execution_done: bool) -> dict[str, Any]:
        payload = {"approval_id": str(approval_id), "execution_done": execution_done}
        return await self.graph.ainvoke(Command(resume=payload), self._config(trip_id, principal))

    async def pending_interrupts(self, trip_id: uuid.UUID) -> list[dict[str, Any]]:
        snapshot = await self.graph.aget_state({"configurable": {"thread_id": f"trip:{trip_id}"}})
        return [{"value": i.value} for task in snapshot.tasks for i in task.interrupts]
