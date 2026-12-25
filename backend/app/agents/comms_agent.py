"""Customer Communications Agent: drafts traveller updates from confirmed operation state.

Hard rule: a message may say a change succeeded only when the operation is SUCCEEDED and
the supplier confirmation reference exists. Otherwise it describes the pending state.
"""

from __future__ import annotations

from app.agents.base import Agent


class CommsAgent(Agent):
    name = "comms-agent"

    def draft(self, *, state: str, label: str, reference: str | None) -> str:
        if state == "succeeded":
            if not reference:
                raise ValueError("A success message requires a supplier confirmation reference")
            return f"Your booking for {label} is confirmed. Supplier reference: {reference}."
        if state == "unknown_outcome":
            return f"We are confirming the status of {label} with the supplier. No charge is repeated, and we will update you."
        if state == "failed":
            return f"We could not complete {label}. Nothing was booked. We will suggest alternatives for approval."
        if state == "approved":
            return f"You approved {label}. We are processing it now and will confirm only once the supplier responds."
        return f"Your request for {label} is awaiting approval. Nothing has been booked yet."
