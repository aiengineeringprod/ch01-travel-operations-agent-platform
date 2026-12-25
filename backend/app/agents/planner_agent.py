"""Itinerary Planner Agent: builds candidate options from the verified supplier catalogue.

Candidates come only from stored supplier snapshots. The planner never invents live
availability; it states the observation time and marks supplier availability as unverified.
"""

from __future__ import annotations

from datetime import datetime

from app.agents.base import Agent, age_days
from app.domain.schemas import CandidateOption, TripBrief

_SOLD_OUT_PREFIX = "SOLDOUT-"
_TIMEOUT_PREFIX = "TIMEOUT-"


class PlannerAgent(Agent):
    name = "planner-agent"

    def run(self, brief: TripBrief, offers: list[dict], now: datetime) -> list[CandidateOption]:
        candidates: list[CandidateOption] = []
        for offer in offers:
            if brief.destinations and offer["location"] not in brief.destinations:
                continue
            if brief.budget_minor is not None and offer["price_minor"] > brief.budget_minor:
                continue
            if "step-free" in brief.accessibility_needs and offer["kind"] == "hotel":
                if not offer["attributes"].get("step_free_access", False):
                    continue
            age = age_days(offer["observed_at"], now)
            confidence = 0.9 if age <= 3 else 0.7 if age <= 14 else 0.5
            notes = [f"Snapshot observed {offer['observed_at'].date().isoformat()} ({age:.0f} days ago)."]
            if age > 7:
                notes.append("Snapshot is stale; re-check the rate before booking.")
            if offer["supplier_ref"].startswith((_SOLD_OUT_PREFIX, _TIMEOUT_PREFIX)):
                notes.append("Supplier availability is not verified for this offer.")
            candidates.append(
                CandidateOption(
                    offer_key=offer["offer_key"],
                    kind=offer["kind"],
                    label=offer["label"],
                    supplier=offer["supplier"],
                    supplier_ref=offer["supplier_ref"],
                    price_minor=offer["price_minor"],
                    currency=offer["currency"],
                    observed_at=offer["observed_at"],
                    citation=offer["citation"],
                    confidence=confidence,
                    uncertainty=" ".join(notes),
                    refundable=offer["attributes"].get("refundable"),
                )
            )
        candidates.sort(key=lambda c: (c.kind, c.price_minor))
        return candidates[:12]
