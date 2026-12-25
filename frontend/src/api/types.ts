export type Role = 'traveler' | 'coordinator' | 'supervisor' | string;

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface Persona {
  actor_id: string;
  display_name: string;
  role: Role;
  tenant_id: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: 'bearer';
  expires_in: number;
  persona: Persona;
}

export interface Me {
  actor_id: string;
  display_name: string;
  role: Role;
  tenant_id: string;
  tenant_kind: 'traveler' | 'corporate';
}

export type TripStatus =
  | 'planning'
  | 'awaiting_selection'
  | 'awaiting_approval'
  | 'booked'
  | 'failed'
  | 'disrupted'
  | 'cancelled';

export type OperationState =
  | 'proposed'
  | 'approved'
  | 'executing'
  | 'succeeded'
  | 'failed'
  | 'unknown_outcome'
  | 'rejected'
  | 'cancelled';

export interface TripBrief {
  origin: string;
  destinations: string[];
  depart_on: string;
  return_on: string;
  travelers: number;
  budget_minor: number;
  currency: string;
  accessibility_needs: string[];
  unknowns: string[];
}

export interface OptionOut {
  id: string;
  kind: 'flight' | 'hotel' | 'rail';
  label: string;
  supplier: string;
  supplier_ref: string;
  price_minor: number;
  currency: string;
  observed_at: string;
  citation: string;
  confidence: number;
  uncertainty: string;
  policy_status: 'compliant' | 'violation' | 'needs_review';
  policy_notes: string[];
}

export interface EvidenceOut {
  chunk_id: string;
  source: string;
  title: string;
  snippet: string;
  observed_at: string;
}

export interface OperationOut {
  id: string;
  trip_id: string;
  type: 'book' | 'cancel' | 'rebook';
  option_id: string | null;
  state: OperationState;
  amount_minor: number;
  currency: string;
  idempotency_key: string;
  supplier_confirmation: { reference: string; confirmed_at: string } | null;
  approval: { id: string; approver_id: string; expires_at: string; consumed_at: string | null } | null;
  failure_reason: string | null;
  created_at: string;
  updated_at: string;
}

export interface TripDetail {
  id: string;
  tenant_id: string;
  owner_id: string;
  status: TripStatus;
  brief: TripBrief;
  options: OptionOut[];
  evidence: EvidenceOut[];
  operations: OperationOut[];
  created_at: string;
  updated_at: string;
}

export interface ApprovalRow {
  approval_id: string;
  operation_id: string;
  requester_id: string;
  approver_id: string;
  action: string;
  amount_minor: number;
  currency: string;
  expires_at: string;
  consumed_at: string | null;
}

export interface ApproveResponse {
  operation: OperationOut;
  approval_token: string;
  approval_expires_at: string;
}

export interface DisruptionEvent {
  id: string;
  external_event_id: string;
  kind: 'weather' | 'supplier_cancellation' | 'delay' | 'schedule_change';
  supplier: string;
  affected_ref: string;
  severity: 'low' | 'medium' | 'high';
  location: string;
  event_time: string;
  summary: string;
  ingested_at: string;
}

export interface ProposalResponse {
  impact: { affected_segments: string[]; severity: string; summary: string };
  alternatives: OptionOut[];
  operation: OperationOut | null;
}

export interface TimelineEvent {
  at: string;
  kind: string;
  actor_id: string;
  message: string;
  state: string | null;
}

export interface TimelineResponse {
  trip_id: string;
  events: TimelineEvent[];
}

export interface AuditRow {
  id: string;
  at: string;
  actor_id: string;
  action: string;
  resource_type: string;
  resource_id: string;
  policy_decision: string;
  approval_id: string | null;
  outcome: string;
  trace_id: string;
}

export interface RunOut {
  id: string;
  status: string;
  documents: number;
  chunks: number;
  embedder: string;
  started_at: string;
  finished_at: string | null;
}

export interface KnowledgeResult {
  chunk_id: string;
  source: string;
  title: string;
  score: number;
  snippet: string;
  observed_at: string;
}

export interface KnowledgeSearchResponse {
  query: string;
  results: KnowledgeResult[];
}

export interface MetricsSummary {
  trips_total: number;
  approvals_total: number;
  policy_denials: number;
  unknown_outcomes: number;
  operations_by_state: Record<OperationState, number>;
}

export interface Problem {
  type: string;
  title: string;
  status: number;
  detail?: string;
  correlation_id?: string;
}
