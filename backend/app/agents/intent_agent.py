"""Intent & Preference Agent: turns a free-text request into a typed TripBrief.

It asks for missing mandatory constraints by listing them in ``unknowns`` and never
invents dates, budgets, availability or prices.
"""

from __future__ import annotations

import re
from datetime import date

from app.agents.base import Agent
from app.domain.schemas import TripBrief

KNOWN_CITIES = ["Lisbon", "Porto", "Tokyo", "Kyoto", "Berlin", "Munich", "Paris", "Madrid"]
_FROM_TO = re.compile(r"\bfrom\s+([A-Z][a-z]+)\s+to\b")
_DATE_RANGE = re.compile(r"(\d{4}-\d{2}-\d{2})\s*(?:to|until|-)\s*(\d{4}-\d{2}-\d{2})")
_DEPART = re.compile(r"depart(?:ure)?\s+(\d{4}-\d{2}-\d{2})")
_TRAVELERS = re.compile(r"(\d+)\s+travell?ers?", re.IGNORECASE)
_BUDGET = re.compile(r"budget\s*(?:of\s*)?([\d,]+)\s*(EUR|USD|GBP|JPY)?", re.IGNORECASE)


class IntentAgent(Agent):
    name = "intent-agent"

    def run(self, request_text: str) -> TripBrief:
        text = request_text.strip()
        origin_match = _FROM_TO.search(text)
        origin = origin_match.group(1) if origin_match else None

        destinations: list[str] = []
        for city in KNOWN_CITIES:
            if re.search(rf"\b{city}\b", text) and city != origin and city not in destinations:
                destinations.append(city)

        depart_on = return_on = None
        range_match = _DATE_RANGE.search(text)
        if range_match:
            depart_on = date.fromisoformat(range_match.group(1))
            return_on = date.fromisoformat(range_match.group(2))
        else:
            depart_match = _DEPART.search(text)
            if depart_match:
                depart_on = date.fromisoformat(depart_match.group(1))

        travelers_match = _TRAVELERS.search(text)
        travelers = int(travelers_match.group(1)) if travelers_match else 1

        budget_minor = None
        currency = None
        budget_match = _BUDGET.search(text)
        if budget_match:
            amount = int(budget_match.group(1).replace(",", ""))
            currency = (budget_match.group(2) or "EUR").upper()
            budget_minor = amount if currency == "JPY" else amount * 100

        accessibility: list[str] = []
        if re.search(r"step[- ]free|wheelchair", text, re.IGNORECASE):
            accessibility.append("step-free")

        unknowns: list[str] = []
        if not destinations:
            unknowns.append("destination")
        if depart_on is None:
            unknowns.append("depart_on")
        if return_on is None:
            unknowns.append("return_on")
        if budget_minor is None:
            unknowns.append("budget")

        return TripBrief(
            origin=origin,
            destinations=destinations,
            depart_on=depart_on,
            return_on=return_on,
            travelers=travelers,
            budget_minor=budget_minor,
            currency=currency,
            accessibility_needs=accessibility,
            unknowns=unknowns,
        )
