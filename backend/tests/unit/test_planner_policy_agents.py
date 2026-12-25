import json
from datetime import UTC, datetime
from pathlib import Path

from app.agents.planner_agent import PlannerAgent
from app.agents.policy_agent import PolicyAgent
from app.domain.schemas import CandidateOption, TripBrief

NOW = datetime(2026, 12, 25, tzinfo=UTC)
FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"


def offers():
    rows = json.loads((FIXTURES / "offers.json").read_text())
    for r in rows:
        r["observed_at"] = datetime.fromisoformat(r["observed_at"].replace("Z", "+00:00"))
    return rows


def test_planner_only_uses_catalogue_offers_within_budget():
    brief = TripBrief(destinations=["Lisbon"], budget_minor=60000, currency="EUR")
    candidates = PlannerAgent().run(brief, offers(), NOW)
    assert candidates, "expected candidates for Lisbon within budget"
    assert all(c.price_minor <= 60000 for c in candidates)
    assert all(c.citation.startswith("supplier:") for c in candidates)
    assert all("not verified" in c.uncertainty for c in candidates if c.supplier_ref.startswith(("TIMEOUT-", "SOLDOUT-")))


def test_planner_marks_stale_snapshots_with_lower_confidence():
    brief = TripBrief(destinations=["Lisbon"])
    candidates = PlannerAgent().run(brief, offers(), NOW)
    premium = next(c for c in candidates if c.offer_key == "LIS-FLT-003")  # observed 2026-12-10
    fresh = next(c for c in candidates if c.offer_key == "LIS-FLT-001")  # observed 2026-12-24
    assert premium.confidence < fresh.confidence
    assert "stale" in premium.uncertainty


def test_step_free_need_filters_hotels_without_step_free_access():
    brief = TripBrief(destinations=["Tokyo"], accessibility_needs=["step-free"])
    hotels = [c for c in PlannerAgent().run(brief, offers(), NOW) if c.kind == "hotel"]
    assert hotels and all(h.offer_key == "TYO-HTL-001" for h in hotels)


def _candidate(**kw):
    base = dict(offer_key="X", kind="flight", label="Direct flight", supplier="S", supplier_ref="R", price_minor=10000,
                currency="EUR", observed_at=NOW, citation="c", confidence=0.9, uncertainty="u", refundable=True)
    base.update(kw)
    return CandidateOption(**base)


RULE = {"max_price_minor": {"flight": 60000, "hotel": 25000}, "refundable_required_above_minor": 40000}


def test_policy_flags_price_over_limit():
    findings = PolicyAgent().run([_candidate(price_minor=70000)], RULE, "corp:v2", NOW)
    assert findings[0].status == "violation"
    assert "exceeds" in findings[0].notes[0]


def test_policy_flags_non_refundable_above_threshold():
    findings = PolicyAgent().run([_candidate(price_minor=45000, refundable=False)], RULE, "corp:v2", NOW)
    assert findings[0].status == "violation"


def test_policy_compliant_candidate_passes():
    findings = PolicyAgent().run([_candidate(price_minor=30000)], RULE, "corp:v2", NOW)
    assert findings[0].status == "compliant" and findings[0].rule_ids == ["corp:v2"]


def test_policy_without_rule_needs_review():
    findings = PolicyAgent().run([_candidate()], None, "none", NOW)
    assert findings[0].status == "needs_review"
