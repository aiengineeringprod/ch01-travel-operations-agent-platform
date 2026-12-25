import type { TripStatus } from '../api/types';

export const WORKFLOW_STEPS = [
  'Traveler request',
  'Typed trip brief',
  'Retrieve context',
  'Planner',
  'Policy check',
  'Traveler selects',
  'Approval gate',
  'Sandbox booking',
  'Verify',
  'Ledger',
  'Notification',
] as const;

/** Index of the step a trip is currently at, derived from trip.status. */
export function currentStepIndex(status: TripStatus): number {
  switch (status) {
    case 'planning':
      return 3;
    case 'awaiting_selection':
      return 5;
    case 'awaiting_approval':
      return 6;
    case 'failed':
      return 7;
    case 'disrupted':
      return 8;
    case 'cancelled':
      return 9;
    case 'booked':
      return WORKFLOW_STEPS.length - 1;
    default:
      return 0;
  }
}
