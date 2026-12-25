/**
 * UI-side hints only. The backend is authoritative; 403 responses are still
 * shown gracefully. Role strings come from /v1/me.
 */
export const canSelectOption = (role?: string | null) =>
  role === 'traveler' || role === 'coordinator';

export const canCreateTrip = (role?: string | null) =>
  role === 'traveler' || role === 'coordinator';

/** Travelers approve their own booking/cancel; supervisors approve exceptions. */
export const canApprove = (role?: string | null) =>
  role === 'traveler' || role === 'supervisor';

export const canRequestCancel = (role?: string | null) =>
  role === 'traveler' || role === 'coordinator';

export const canReconcile = (role?: string | null) => role === 'supervisor';

export const canIngestEvents = (role?: string | null) => role === 'supervisor';

export const canRunIngestion = (role?: string | null) => role === 'supervisor';

export const canSeeAudit = (role?: string | null) => role === 'supervisor';
