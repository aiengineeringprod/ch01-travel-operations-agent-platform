"""Idempotent demo seed: tenants, personas, supplier catalogue, policy versions, events and one ingestion run.

Run with: python -m app.seed   (the compose api service runs it after migrations)
"""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime

from app.core.config import FIXTURES_DIR, get_settings
from app.db.models import Actor, DisruptionEvent, PolicyRule, SupplierOffer, Tenant
from app.db.session import get_session_factory
from app.embeddings.factory import get_embedder
from app.ingestion.pipeline import run_ingestion
from sqlalchemy import select

PERSONA_ACTOR_IDS: dict[str, uuid.UUID] = {
    "traveler-a": uuid.UUID("00000000-0000-4000-8000-0000000000a1"),
    "traveler-b": uuid.UUID("00000000-0000-4000-8000-0000000000b1"),
    "coordinator-acme": uuid.UUID("00000000-0000-4000-8000-0000000000c1"),
    "supervisor-acme": uuid.UUID("00000000-0000-4000-8000-0000000000d1"),
}


def _load(name: str):
    return json.loads((FIXTURES_DIR / name).read_text(encoding="utf-8"))


def _aware(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


async def seed_database() -> dict[str, int]:
    settings = get_settings()
    counts = {"tenants": 0, "actors": 0, "offers": 0, "policies": 0, "events": 0}
    async with get_session_factory()() as session:
        for t in _load("personas.json")["tenants"]:
            if await session.get(Tenant, uuid.UUID(t["id"])) is None:
                session.add(Tenant(id=uuid.UUID(t["id"]), kind=t["kind"], name=t["name"]))
                counts["tenants"] += 1
        await session.flush()
        for a in _load("personas.json")["actors"]:
            if await session.get(Actor, uuid.UUID(a["id"])) is None:
                session.add(Actor(id=uuid.UUID(a["id"]), tenant_id=uuid.UUID(a["tenant_id"]), role=a["role"], display_name=a["display_name"]))
                counts["actors"] += 1
        for o in _load("offers.json"):
            if (await session.scalar(select(SupplierOffer.id).where(SupplierOffer.offer_key == o["offer_key"]))) is None:
                session.add(SupplierOffer(
                    offer_key=o["offer_key"], kind=o["kind"], supplier=o["supplier"], supplier_ref=o["supplier_ref"], label=o["label"],
                    location=o["location"], price_minor=o["price_minor"], currency=o["currency"], observed_at=_aware(o["observed_at"]),
                    citation=o["citation"], attributes=o["attributes"],
                ))
                counts["offers"] += 1
        for p in _load("policy_rules.json"):
            exists = await session.scalar(select(PolicyRule.id).where(PolicyRule.key == p["key"], PolicyRule.version == p["version"]))
            if exists is None:
                session.add(PolicyRule(key=p["key"], version=p["version"], tenant_kind=p["tenant_kind"], title=p["title"], rule=p["rule"]))
                counts["policies"] += 1
        for e in _load("disruptions.json"):
            if (await session.scalar(select(DisruptionEvent.id).where(DisruptionEvent.external_event_id == e["external_event_id"]))) is None:
                session.add(DisruptionEvent(
                    external_event_id=e["external_event_id"], kind=e["kind"], supplier=e["supplier"], affected_ref=e["affected_ref"],
                    severity=e["severity"], location=e["location"], event_time=_aware(e["event_time"]), summary=e["summary"], payload=e["payload"],
                ))
                counts["events"] += 1
        await session.commit()
        run = await run_ingestion(session, settings, get_embedder(settings))
        counts["chunks_ingested"] = run.chunks
    return counts


if __name__ == "__main__":
    print(json.dumps(asyncio.run(seed_database())))
