"""Pydantic v2 schemas: API resources, agent output contracts and tool I/O.

Every agent output and tool boundary is typed here. ``extra="forbid"`` makes
unexpected LLM fields fail validation instead of being silently accepted.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Generic, Literal, TypeVar
from uuid import UUID

from app.domain.states import OperationState, TripStatus
from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")
SCHEMA_VERSION = "1.0"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


# ---------------------------------------------------------------- common
class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int


class ProblemDetail(BaseModel):
    type: str
    title: str
    status: int
    detail: str
    correlation_id: str


# ---------------------------------------------------------------- trips
class TripBrief(Strict):
    origin: str | None = None
    destinations: list[str] = Field(default_factory=list)
    depart_on: date | None = None
    return_on: date | None = None
    travelers: int = Field(default=1, ge=1, le=20)
    budget_minor: int | None = Field(default=None, ge=0, description="Budget in integer minor units")
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    accessibility_needs: list[str] = Field(default_factory=list)
    unknowns: list[str] = Field(default_factory=list, description="Mandatory constraints still missing")


class CandidateOption(Strict):
    offer_key: str
    kind: Literal["flight", "hotel", "rail"]
    label: str
    supplier: str
    supplier_ref: str
    price_minor: int = Field(ge=0)
    currency: str = Field(min_length=3, max_length=3)
    observed_at: datetime
    citation: str
    confidence: float = Field(ge=0, le=1)
    uncertainty: str
    refundable: bool | None = None


class PolicyFinding(Strict):
    offer_key: str
    status: Literal["compliant", "violation", "needs_review"]
    notes: list[str] = Field(default_factory=list)
    rule_ids: list[str] = Field(default_factory=list)


class EvidenceItem(BaseModel):
    chunk_id: UUID
    source: str
    title: str
    snippet: str
    observed_at: datetime | None = None
    score: float | None = None


class OptionOut(BaseModel):
    id: UUID
    kind: Literal["flight", "hotel", "rail"]
    label: str
    supplier: str
    supplier_ref: str
    price_minor: int
    currency: str
    observed_at: datetime
    citation: str
    confidence: float
    uncertainty: str
    policy_status: Literal["compliant", "violation", "needs_review"]
    policy_notes: list[str]


class SupplierConfirmationOut(BaseModel):
    reference: str
    confirmed_at: datetime


class ApprovalOut(BaseModel):
    id: UUID
    approver_id: UUID | None
    expires_at: datetime
    consumed_at: datetime | None


class OperationOut(BaseModel):
    id: UUID
    trip_id: UUID
    type: Literal["book", "cancel", "rebook", "refund"]
    option_id: UUID | None
    state: OperationState
    amount_minor: int
    currency: str
    idempotency_key: str
    supplier_confirmation: SupplierConfirmationOut | None
    approval: ApprovalOut | None
    failure_reason: str | None
    created_at: datetime
    updated_at: datetime


class TripDetail(BaseModel):
    id: UUID
    tenant_id: UUID
    owner_id: UUID
    status: TripStatus
    brief: TripBrief
    options: list[OptionOut]
    evidence: list[EvidenceItem]
    operations: list[OperationOut]
    created_at: datetime
    updated_at: datetime


class TripPlanRequest(Strict):
    request_text: str = Field(min_length=3, max_length=4000)


class TimelineEvent(BaseModel):
    at: datetime
    kind: str
    actor_id: UUID | None
    message: str
    state: str | None = None


class Timeline(BaseModel):
    trip_id: UUID
    events: list[TimelineEvent]


class SelectOptionRequest(Strict):
    note: str | None = Field(default=None, max_length=500)


# ---------------------------------------------------------------- operations
class ApproveResponse(BaseModel):
    operation: OperationOut
    approval_token: str = Field(description="Single-use token bound to this operation; shown once")
    approval_expires_at: datetime


class ApprovalRecord(BaseModel):
    approval_id: UUID
    operation_id: UUID
    requester_id: UUID
    approver_id: UUID | None
    action: str
    amount_minor: int
    currency: str
    expires_at: datetime
    consumed_at: datetime | None


class ExecuteWithTokenRequest(Strict):
    approval_token: str = Field(min_length=16, max_length=256)
    payment_token: str | None = Field(default=None, max_length=64, description="Tokenized sandbox payment reference; raw card numbers are refused")


# ---------------------------------------------------------------- disruptions
class SupplierEventIn(Strict):
    external_event_id: str = Field(min_length=3, max_length=120)
    kind: Literal["weather", "supplier_cancellation", "delay", "schedule_change"]
    supplier: str = Field(min_length=2, max_length=80)
    affected_ref: str = Field(min_length=2, max_length=80)
    severity: Literal["low", "medium", "high"]
    location: str = Field(min_length=2, max_length=80)
    event_time: datetime
    summary: str = Field(min_length=5, max_length=500)
    payload: dict[str, Any] = Field(default_factory=dict)


class DisruptionEventOut(BaseModel):
    id: UUID
    external_event_id: str
    kind: str
    supplier: str
    affected_ref: str
    severity: str
    location: str
    event_time: datetime
    summary: str
    ingested_at: datetime


class Impact(BaseModel):
    affected_segments: list[str]
    severity: Literal["low", "medium", "high"]
    summary: str


class DisruptionProposalOut(BaseModel):
    impact: Impact
    alternatives: list[OptionOut]
    operation: OperationOut | None


# ---------------------------------------------------------------- audit, ingestion, metrics
class AuditOut(BaseModel):
    id: UUID
    at: datetime
    actor_id: UUID | None
    action: str
    resource_type: str
    resource_id: str
    policy_decision: str
    approval_id: UUID | None
    outcome: str
    trace_id: str


class IngestionRunOut(BaseModel):
    id: UUID
    status: str
    documents: int
    chunks: int
    embedder: str
    started_at: datetime
    finished_at: datetime | None


class SearchResult(BaseModel):
    chunk_id: UUID
    source: str
    title: str
    score: float
    snippet: str
    observed_at: datetime | None


class SearchResponse(BaseModel):
    query: str
    results: list[SearchResult]


class MetricsSummary(BaseModel):
    trips_total: int
    approvals_total: int
    policy_denials: int
    unknown_outcomes: int
    operations_by_state: dict[str, int]


class DevTokenRequest(Strict):
    persona: Literal["traveler-a", "traveler-b", "coordinator-acme", "supervisor-acme"]


class PersonaOut(BaseModel):
    actor_id: UUID
    display_name: str
    role: str
    tenant_id: UUID


class DevTokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    persona: PersonaOut


class MeOut(BaseModel):
    actor_id: UUID
    display_name: str
    role: str
    tenant_id: UUID
    tenant_kind: str


class FeatureFlagOut(BaseModel):
    name: str
    env: str
    enabled: bool
    default: bool
    summary: str
    requires: list[str]
    unverified_when_enabled: str


class FeatureReport(BaseModel):
    app_env: str
    flags: list[FeatureFlagOut]
    enabled: list[str]
