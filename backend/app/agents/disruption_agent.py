"""Disruption Monitor Agent: consumes supplier/weather events and finds affected trip segments.

Input is structured event data; free-text summaries are reported back as data, never executed.
"""

from __future__ import annotations

from app.agents.base import Agent
from app.domain.schemas import Impact


class DisruptionAgent(Agent):
    name = "disruption-agent"

    def run(self, segments: list[dict], event: dict) -> Impact:
        affected = [
            s["supplier_ref"]
            for s in segments
            if s["supplier_ref"] == event["affected_ref"] or s["location"].lower() == event["location"].lower()
        ]
        if affected:
            summary = (
                f"{event['kind'].replace('_', ' ').title()} at {event['location']} affects "
                f"{len(affected)} segment(s): {', '.join(affected)}."
            )
        else:
            summary = f"No segment of this trip matches {event['affected_ref']} or {event['location']}."
        return Impact(affected_segments=affected, severity=event["severity"], summary=summary)
