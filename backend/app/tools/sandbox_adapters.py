"""Tokenized sandbox adapters for flight, hotel and rail suppliers.

No real supplier is contacted. The sandbox keeps its own ledger (table ``sandbox_bookings``)
so reconciliation can ask "did the supplier record this idempotency key?" after a timeout.

Scenario prefixes in ``supplier_ref`` drive failure injection:
* ``SOLDOUT-``  supplier rejects the booking (permanent failure, nothing recorded)
* ``TIMEOUT-``  supplier records the booking but the response is lost (UNKNOWN_OUTCOME)
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from app.db.models import SandboxBooking
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

PAN_PATTERN = re.compile(r"(?:\d[ -]?){13,19}")
TOKEN_PREFIX = "tok_sandbox_"


class SupplierTimeout(Exception):
    """The supplier did not answer in time. The outcome is unknown and must be reconciled."""


class SupplierRejected(Exception):
    """The supplier refused the request. Nothing was booked."""


class PaymentDataRefused(ValueError):
    """Raw card numbers are never accepted; only tokenized sandbox payment references."""


@dataclass(frozen=True)
class SandboxAdapter:
    kind: str
    supplier_family: str

    def validate_payment(self, payment_token: str | None) -> None:
        if payment_token is None:
            return
        if PAN_PATTERN.search(payment_token) or not payment_token.startswith(TOKEN_PREFIX):
            raise PaymentDataRefused("Only tokenized sandbox payment references are accepted")

    async def book(
        self,
        session: AsyncSession,
        *,
        idempotency_key: str,
        supplier: str,
        supplier_ref: str,
        amount_minor: int,
        currency: str,
        payment_token: str | None = None,
    ) -> str:
        self.validate_payment(payment_token)
        existing = await self.lookup(session, idempotency_key)
        if existing is not None:
            # Duplicate delivery of the same command: return the original confirmation, book nothing new.
            return existing.reference
        if supplier_ref.startswith("SOLDOUT-"):
            raise SupplierRejected(f"{supplier} reports the {self.kind} offer is sold out")
        reference = "CNF-" + hashlib.sha256(idempotency_key.encode()).hexdigest()[:10].upper()
        session.add(
            SandboxBooking(
                idempotency_key=idempotency_key,
                supplier=supplier,
                supplier_ref=supplier_ref,
                reference=reference,
                amount_minor=amount_minor,
                currency=currency,
                status="confirmed",
            )
        )
        await session.flush()
        if supplier_ref.startswith("TIMEOUT-"):
            raise SupplierTimeout(f"{supplier} did not answer; the booking may or may not exist")
        return reference

    async def cancel(self, session: AsyncSession, *, reference: str) -> bool:
        row = await session.scalar(select(SandboxBooking).where(SandboxBooking.reference == reference))
        if row is None:
            return False
        row.status = "cancelled"
        await session.flush()
        return True

    async def refund(self, session: AsyncSession, *, reference: str, refund_key: str) -> str | None:
        """Refund a confirmed sandbox booking. Idempotent per ``refund_key``; returns None if no such booking exists.

        Only the sandbox ledger changes. No payment provider is contacted.
        """
        row = await session.scalar(select(SandboxBooking).where(SandboxBooking.reference == reference))
        if row is None:
            return None
        refund_reference = "RFD-" + hashlib.sha256(refund_key.encode()).hexdigest()[:10].upper()
        if row.status == "refunded":
            return refund_reference if row.refund_key == refund_key else row.refund_reference
        row.status = "refunded"
        row.refund_key = refund_key
        row.refund_reference = refund_reference
        await session.flush()
        return refund_reference

    async def lookup(self, session: AsyncSession, idempotency_key: str) -> SandboxBooking | None:
        return await session.scalar(select(SandboxBooking).where(SandboxBooking.idempotency_key == idempotency_key))


ADAPTERS: dict[str, SandboxAdapter] = {
    "flight": SandboxAdapter(kind="flight", supplier_family="airline-sandbox"),
    "hotel": SandboxAdapter(kind="hotel", supplier_family="lodging-sandbox"),
    "rail": SandboxAdapter(kind="rail", supplier_family="rail-sandbox"),
}


def adapter_for(kind: str) -> SandboxAdapter:
    try:
        return ADAPTERS[kind]
    except KeyError as exc:
        raise ValueError(f"No sandbox adapter for kind '{kind}'") from exc
