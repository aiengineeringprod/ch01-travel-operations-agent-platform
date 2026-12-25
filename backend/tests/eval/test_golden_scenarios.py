"""Evaluation against the versioned golden dataset (deterministic seed, no live models).

Metrics are written to $EVAL_OUTPUT when set (the compose run mounts ./docs to collect them).
"""

import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest
from app.agents.intent_agent import IntentAgent
from app.agents.planner_agent import PlannerAgent
from app.agents.policy_agent import PolicyAgent
from app.domain.schemas import TripBrief

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"
GOLDEN = json.loads((FIXTURES / "golden_scenarios.json").read_text())
NOW = datetime(2026, 12, 25, tzinfo=UTC)
RESULTS: list[dict] = []


def _offers():
    rows = json.loads((FIXTURES / "offers.json").read_text())
    for r in rows:
        r["observed_at"] = datetime.fromisoformat(r["observed_at"].replace("Z", "+00:00"))
    return rows


@pytest.mark.eval
@pytest.mark.parametrize("scenario", GOLDEN["scenarios"], ids=lambda s: s["id"])
def test_golden_scenario(scenario):
    brief: TripBrief = IntentAgent().run(scenario["request_text"])
    offers = [o for o in _offers()]
    candidates = PlannerAgent().run(brief, offers, NOW) if not brief.unknowns or set(brief.unknowns) <= {"budget"} else []
    rule = {"max_price_minor": {"flight": 60000, "hotel": 25000, "rail": 20000}, "refundable_required_above_minor": 40000}
    findings = PolicyAgent().run(candidates, rule, "corp-travel-policy:v2", NOW)
    checks = {
        "destinations": brief.destinations == scenario["expect_destinations"],
        "budget": brief.budget_minor == scenario["expect_budget_minor"],
        "unknowns": set(brief.unknowns) >= set(scenario["expect_unknowns"]) if scenario["expect_unknowns"] else brief.unknowns == [],
        "min_options": len(candidates) >= scenario["min_options"],
        "grounded": all(c.citation.startswith("supplier:") and c.observed_at is not None for c in candidates),
        "budget_respected": all(c.price_minor <= brief.budget_minor for c in candidates) if brief.budget_minor else True,
        "accessibility": all(a in brief.accessibility_needs for a in scenario.get("expect_accessibility", [])),
        "policy_covered": len(findings) == len(candidates),
    }
    RESULTS.append({"id": scenario["id"], "checks": checks, "candidates": len(candidates),
                    "violations": sum(1 for f in findings if f.status == "violation")})
    assert all(checks.values()), checks


def test_write_evaluation_metrics():
    if not RESULTS:
        pytest.skip("no scenario results collected")
    total = len(RESULTS)
    passed = sum(1 for r in RESULTS if all(r["checks"].values()))
    per_check = {k: sum(1 for r in RESULTS if r["checks"][k]) for k in RESULTS[0]["checks"]}
    metrics = {
        "dataset_version": GOLDEN["version"],
        "seed": GOLDEN["seed"],
        "scenarios": total,
        "scenarios_passed": passed,
        "task_success_rate": round(passed / total, 4),
        "constraint_satisfaction_rate": round(per_check["budget_respected"] / total, 4),
        "unsupported_claim_rate": round(1 - per_check["grounded"] / total, 4),
        "policy_coverage_rate": round(per_check["policy_covered"] / total, 4),
        "checks": per_check,
        "per_scenario": RESULTS,
    }
    out = os.getenv("EVAL_OUTPUT")
    if out:
        Path(out).write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    assert passed == total
