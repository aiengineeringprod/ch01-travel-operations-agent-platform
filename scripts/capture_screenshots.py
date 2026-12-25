"""Playwright (Chromium) capture of the RUNNING app. Writes PNGs to docs/screenshots/.

Prerequisites: `docker compose up -d --build` is healthy, then:
    pip install playwright==1.66.1 && playwright install chromium
    python3 scripts/capture_screenshots.py

The script seeds demo activity through the public HTTP API (real workflow runs, not mocked
data), then drives the UI with Chromium and saves one screenshot per screen.
Environment: WEB_URL (default http://localhost:3001), API_URL (default http://localhost:8001).
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.request
import uuid
from pathlib import Path

from playwright.sync_api import Page, expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "screenshots"
WEB = os.getenv("WEB_URL", "http://localhost:3001").rstrip("/")
API = os.getenv("API_URL", "http://localhost:8001").rstrip("/")


def api(method: str, path: str, token: str | None = None, body: dict | None = None, key: str | None = None) -> dict:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if key:
        headers["Idempotency-Key"] = key
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{API}{path}", data=data, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 - local demo API
        return json.loads(resp.read() or b"{}")


def token_for(persona: str) -> str:
    return api("POST", "/v1/auth/dev-token", body={"persona": persona})["access_token"]


def seed_demo_activity() -> dict[str, str]:
    """Creates real trips and operations through the API so every screen has live data."""
    traveler = token_for("traveler-a")
    booked = api("POST", "/v1/trips/plan", traveler, {"request_text": "Trip from Porto to Lisbon from 2027-03-10 to 2027-03-14 budget 1200 EUR for 1 traveler"})
    flight = next(o for o in booked["options"] if o["kind"] == "flight" and "Direct" in o["label"])
    op = api("POST", f"/v1/trips/{booked['id']}/options/{flight['id']}/select", traveler, key=f"shot-{uuid.uuid4().hex}")
    approved = api("POST", f"/v1/operations/{op['id']}/approve", traveler)
    api("POST", f"/v1/operations/{op['id']}/execute", traveler, {"approval_token": approved["approval_token"]})

    timeout_trip = api("POST", "/v1/trips/plan", traveler, {"request_text": "Lisbon from 2027-05-02 to 2027-05-05 budget 800 EUR for 1 traveler"})
    baixa = next(o for o in timeout_trip["options"] if "Baixa" in o["label"])
    op2 = api("POST", f"/v1/trips/{timeout_trip['id']}/options/{baixa['id']}/select", traveler, key=f"shot-{uuid.uuid4().hex}")
    approved2 = api("POST", f"/v1/operations/{op2['id']}/approve", traveler)
    api("POST", f"/v1/operations/{op2['id']}/execute", traveler, {"approval_token": approved2["approval_token"]})

    pending = api("POST", "/v1/trips/plan", traveler, {"request_text": "Berlin from 2027-06-01 to 2027-06-04 budget 900 EUR for 1 traveler"})
    berlin = next(o for o in pending["options"] if o["kind"] == "flight" and "refundable" in o["label"].lower())
    api("POST", f"/v1/trips/{pending['id']}/options/{berlin['id']}/select", traveler, key=f"shot-{uuid.uuid4().hex}")

    event = api("GET", "/v1/supplier-events?limit=1", token_for("supervisor-acme"))["items"][0]
    proposal = api("POST", f"/v1/trips/{booked['id']}/disruptions/{event['id']}/proposals", traveler)
    return {"booked_trip": booked["id"], "pending_trip": pending["id"], "event": event["id"], "proposal_state": (proposal.get("operation") or {}).get("state", "none")}


def shot(page: Page, name: str, settle: float = 1.2) -> None:
    time.sleep(settle)
    page.screenshot(path=str(OUT / name), full_page=False)
    print(f"saved {name}")


def login(page: Page, persona_label: str) -> None:
    page.goto(f"{WEB}/login")
    page.evaluate("sessionStorage.clear()")
    page.goto(f"{WEB}/login")
    page.get_by_role("button", name=re.compile(persona_label)).click()
    page.wait_for_url(re.compile(r".*/$|.*/(requests|approvals|operations|audit|dashboard)?$"), timeout=15000)


def open_(page: Page, path: str, heading: str | None = None) -> None:
    page.goto(f"{WEB}{path}")
    if heading:
        expect(page.get_by_role("heading", name=re.compile(heading))).to_be_visible(timeout=15000)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    ids = seed_demo_activity()
    print("seeded", ids)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
        page = ctx.new_page()

        page.goto(f"{WEB}/login")
        shot(page, "01-login.png")

        login(page, "Traveler A")
        open_(page, "/", "Dashboard|Operations overview")
        shot(page, "02-dashboard.png", 2.0)

        open_(page, "/requests", "Trip Requests")
        page.locator("textarea").first.fill("Trip from Porto to Lisbon from 2027-03-10 to 2027-03-14 budget 1200 EUR for 1 traveler")
        shot(page, "03-trip-requests.png", 0.6)
        page.get_by_role("button", name=re.compile("Plan|Submit|Create", re.I)).first.click()
        page.wait_for_url(re.compile(r".*/trips/.*"), timeout=20000)
        expect(page.get_by_text(re.compile("Options|Candidate", re.I)).first).to_be_visible(timeout=15000)
        shot(page, "04-trip-workflow.png", 2.0)

        open_(page, f"/trips/{ids['booked_trip']}", None)
        shot(page, "05-booked-trip-timeline.png", 2.0)

        open_(page, "/approvals", "Approvals")
        shot(page, "06-approval-gate.png", 1.8)

        open_(page, "/operations", "Operations")
        shot(page, "07-operations-states.png", 1.5)

        login(page, "Supervisor")
        open_(page, "/audit", "Audit")
        shot(page, "08-audit.png", 1.2)

        open_(page, "/disruptions", "Disruptions")
        shot(page, "09-disruptions.png", 1.2)

        open_(page, "/ingestion", "Ingestion")
        shot(page, "10-ingestion.png", 1.2)

        open_(page, "/kb/glossary", "Term glossary")
        shot(page, "11-kb-glossary.png")

        open_(page, "/kb/about", "About this Project")
        shot(page, "12-kb-about.png")

        open_(page, "/kb/tools", "Tools")
        shot(page, "13-kb-tools-frameworks.png")

        open_(page, "/kb/code", "Explain the Code")
        shot(page, "14-kb-explain-code.png")

        open_(page, "/kb/api", "API Reference")
        shot(page, "15-kb-api-reference.png", 2.0)

        open_(page, "/kb/quiz", "Check My Understanding")
        shot(page, "16-kb-check-my-understanding.png")

        page.goto(f"{WEB}/api/docs")
        time.sleep(3)
        shot(page, "17-swagger-ui.png", 1.0)

        browser.close()
    print(f"captured {len(list(OUT.glob('*.png')))} screenshots in {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
