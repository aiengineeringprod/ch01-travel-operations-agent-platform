"""Shared base for agents. Agents are logical roles implemented as plain, unit-testable classes.

Rules every agent follows:
* Inputs and outputs are typed Pydantic models (see app/domain/schemas.py).
* Agents never execute side effects. Only the orchestrator and tool registry do.
* LLM text is used for narrative wording only; it never decides money, availability or approval.
"""

from __future__ import annotations

from datetime import UTC, datetime

from app.llm.client import LLMClient


class Agent:
    name: str = "agent"

    def __init__(self, llm: LLMClient | None = None):
        self.llm = llm

    @staticmethod
    def now() -> datetime:
        return datetime.now(UTC)


def age_days(observed_at: datetime, now: datetime) -> float:
    if observed_at.tzinfo is None:
        observed_at = observed_at.replace(tzinfo=UTC)
    return max((now - observed_at).total_seconds() / 86400, 0.0)
