"""Policy & Eligibility Agent: checks candidates against versioned policy rules.

Deterministic rules decide compliance; the output names the rule version that was applied.
"""

from __future__ import annotations

from datetime import datetime

from app.agents.base import Agent, age_days
from app.domain.schemas import CandidateOption, PolicyFinding


class PolicyAgent(Agent):
    name = "policy-agent"

    def run(self, candidates: list[CandidateOption], rule: dict | None, rule_id: str, now: datetime) -> list[PolicyFinding]:
        findings: list[PolicyFinding] = []
        for c in candidates:
            if rule is None:
                findings.append(PolicyFinding(offer_key=c.offer_key, status="needs_review", notes=["No policy rule configured."]))
                continue
            notes: list[str] = []
            status = "compliant"
            limit = rule.get("max_price_minor", {}).get(c.kind)
            if limit is not None and c.price_minor > limit:
                status = "violation"
                notes.append(f"Price exceeds the {c.kind} limit of {limit} minor units.")
            refundable_above = rule.get("refundable_required_above_minor")
            refundable = c.refundable
            if refundable_above is not None and c.price_minor > refundable_above and refundable is False:
                status = "violation"
                notes.append("Non-refundable above the refundable-required threshold.")
            if refundable is None and status == "compliant":
                status = "needs_review"
                notes.append("Refundability is not stated by the supplier.")
            if age_days(c.observed_at, now) > 7 and status == "compliant":
                status = "needs_review"
                notes.append("Policy check uses a stale snapshot.")
            findings.append(PolicyFinding(offer_key=c.offer_key, status=status, notes=notes or ["Within policy."], rule_ids=[rule_id]))
        return findings

