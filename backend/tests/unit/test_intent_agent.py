from datetime import date

from app.agents.intent_agent import IntentAgent


def test_parses_origin_destination_dates_budget_and_travelers():
    brief = IntentAgent().run("Trip from Porto to Lisbon from 2027-03-10 to 2027-03-14 budget 1200 EUR for 1 traveler")
    assert brief.origin == "Porto"
    assert brief.destinations == ["Lisbon"]
    assert brief.depart_on == date(2027, 3, 10)
    assert brief.return_on == date(2027, 3, 14)
    assert brief.budget_minor == 120000
    assert brief.currency == "EUR"
    assert brief.unknowns == []


def test_missing_mandatory_constraints_are_listed_not_invented():
    brief = IntentAgent().run("Berlin city break next month, nothing else decided")
    assert brief.destinations == ["Berlin"]
    assert brief.depart_on is None and brief.return_on is None and brief.budget_minor is None
    assert set(brief.unknowns) == {"depart_on", "return_on", "budget"}


def test_jpy_budget_is_not_scaled_and_accessibility_is_captured():
    brief = IntentAgent().run("Tokyo 2027-04-01 to 2027-04-08 budget 300000 JPY, step-free access needed, 2 travelers")
    assert brief.budget_minor == 300000
    assert brief.currency == "JPY"
    assert brief.accessibility_needs == ["step-free"]
    assert brief.travelers == 2


def test_no_destination_is_flagged():
    brief = IntentAgent().run("I want a holiday somewhere warm")
    assert "destination" in brief.unknowns
