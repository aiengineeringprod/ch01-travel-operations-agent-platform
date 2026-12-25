"""Explicit state machines. Every state change goes through ``assert_transition``."""

from __future__ import annotations

from enum import StrEnum


class OperationState(StrEnum):
    PROPOSED = "proposed"
    APPROVED = "approved"
    EXECUTING = "executing"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    UNKNOWN_OUTCOME = "unknown_outcome"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class TripStatus(StrEnum):
    PLANNING = "planning"
    AWAITING_SELECTION = "awaiting_selection"
    AWAITING_APPROVAL = "awaiting_approval"
    BOOKED = "booked"
    FAILED = "failed"
    DISRUPTED = "disrupted"
    CANCELLED = "cancelled"


OPERATION_TRANSITIONS: dict[OperationState, frozenset[OperationState]] = {
    OperationState.PROPOSED: frozenset({OperationState.APPROVED, OperationState.REJECTED, OperationState.CANCELLED}),
    OperationState.APPROVED: frozenset({OperationState.EXECUTING, OperationState.CANCELLED}),
    OperationState.EXECUTING: frozenset({OperationState.SUCCEEDED, OperationState.FAILED, OperationState.UNKNOWN_OUTCOME}),
    # Unknown outcomes are never retried blindly; only reconciliation may resolve them.
    OperationState.UNKNOWN_OUTCOME: frozenset({OperationState.SUCCEEDED, OperationState.FAILED}),
    OperationState.SUCCEEDED: frozenset(),
    OperationState.FAILED: frozenset(),
    OperationState.REJECTED: frozenset(),
    OperationState.CANCELLED: frozenset(),
}

TERMINAL_OPERATION_STATES = frozenset(s for s, nxt in OPERATION_TRANSITIONS.items() if not nxt)


class InvalidTransition(Exception):
    def __init__(self, current: str, target: str):
        super().__init__(f"Illegal operation transition {current} -> {target}")
        self.current = current
        self.target = target


def can_transition(current: OperationState | str, target: OperationState | str) -> bool:
    return OperationState(target) in OPERATION_TRANSITIONS[OperationState(current)]


def assert_transition(current: OperationState | str, target: OperationState | str) -> OperationState:
    if not can_transition(current, target):
        raise InvalidTransition(str(current), str(target))
    return OperationState(target)
