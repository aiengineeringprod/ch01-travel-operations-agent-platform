import json
from datetime import UTC, datetime
from pathlib import Path

from app.agents.comms_agent import CommsAgent
from app.agents.disruption_agent import DisruptionAgent
from app.agents.rebooking_agent import RebookingAgent
from app.domain.schemas import Impact

NOW = datetime(2026, 12, 25, tzinfo=UTC)
FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"


def catalogue():
    rows = json.loads((FIXTURES / "offers.json").read_text())
    for r in rows:
        r["observed_at"] = datetime.fromisoformat(r["observed_at"].replace("Z", "+00:00"))
    return rows


def test_impact_matches_affected_supplier_ref():
    segments = [{"supplier_ref": "SL-LIS-100", "location": "Lisbon", "kind": "flight"}]
    event = {"affected_ref": "SL-LIS-100", "location": "Lisbon", "kind": "weather", "severity": "high"}
    impact = DisruptionAgent().run(segments, event)
    assert impact.affected_segments == ["SL-LIS-100"]
    assert impact.severity == "high"


def test_impact_is_empty_when_nothing_matches():
    impact = DisruptionAgent().run([{"supplier_ref": "X", "location": "Paris", "kind": "rail"}], {"affected_ref": "Y", "location": "Berlin", "kind": "delay", "severity": "low"})
    assert impact.affected_segments == []


def test_rebooking_offers_at_least_two_alternatives_when_fixtures_support_it():
    impact = Impact(affected_segments=["SL-LIS-100"], severity="high", summary="s")
    segments = [{"supplier_ref": "SL-LIS-100", "location": "Lisbon", "kind": "flight"}]
    alternatives = RebookingAgent().run(impact, segments, catalogue(), NOW)
    keys = {a.offer_key for a in alternatives}
    assert len(alternatives) >= 2 and "SL-LIS-100" not in {a.supplier_ref for a in alternatives}
    assert keys <= {"LIS-FLT-002", "LIS-FLT-003"}


def test_rebooking_berlin_hotel_has_two_alternatives():
    impact = Impact(affected_segments=["HS-BER-HTL-4"], severity="medium", summary="s")
    segments = [{"supplier_ref": "HS-BER-HTL-4", "location": "Berlin", "kind": "hotel"}]
    alternatives = RebookingAgent().run(impact, segments, catalogue(), NOW)
    assert len(alternatives) >= 2


def test_comms_never_claims_success_without_confirmation():
    agent = CommsAgent()
    assert "confirmed" in agent.draft(state="succeeded", label="Hotel", reference="CNF-1")
    for state in ["proposed", "approved", "unknown_outcome", "failed"]:
        text = agent.draft(state=state, label="Hotel", reference=None).lower()
        assert "is confirmed" not in text and "booking for" not in text
    try:
        agent.draft(state="succeeded", label="Hotel", reference=None)
    except ValueError:
        pass
    else:
        raise AssertionError("success message without a supplier reference must be refused")
