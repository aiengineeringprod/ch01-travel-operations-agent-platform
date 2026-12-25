"""Per-request or per-workflow runtime context passed to tools and graph nodes."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from app.core.auth import Principal
from app.core.config import Settings
from app.llm.client import LLMClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker


@dataclass
class RunContext:
    session_factory: async_sessionmaker[AsyncSession]
    settings: Settings
    principal: Principal
    llm: LLMClient
    embedder: Any
    # True only for the LangGraph orchestrator acting as the trusted worker identity.
    internal_worker: bool = False
    extra: dict[str, Any] = field(default_factory=dict)
