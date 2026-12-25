"""Rebooking Coordinator Agent: proposes alternatives only. It never books, cancels or pays.

Every proposal it returns becomes a PROPOSED operation that needs human approval.
"""

from __future__ import annotations

from datetime import datetime

from app.agents.base import Agent
from app.agents.planner_agent import PlannerAgent
from app.domain.schemas import CandidateOption, Impact


class RebookingAgent(Agent):
    name = "rebooking-agent"

    def run(self, impact: Impact, segments: list[dict], catalogue: list[dict], now: datetime) -> list[CandidateOption]:
        if not impact.affected_segments:
            return []
        affected_kinds = {s["kind"] for s in segments if s["supplier_ref"] in impact.affected_segments}
        affected_refs = set(impact.affected_segments)
        locations = {s["location"] for s in segments if s["supplier_ref"] in affected_refs}
        pool = [
            o
            for o in catalogue
            if o["kind"] in affected_kinds and o["location"] in locations and o["supplier_ref"] not in affected_refs
        ]
        # Reuse the planner's freshness and uncertainty wording without re-ranking business rules.
        planner = PlannerAgent(self.llm)
        return planner.run(_open_brief(locations), pool, now)


def _open_brief(locations: set[str]):
    from app.domain.schemas import TripBrief

    return TripBrief(destinations=sorted(locations), travelers=1)
