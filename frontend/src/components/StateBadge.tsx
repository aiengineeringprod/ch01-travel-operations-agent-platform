import type { OperationState } from '../api/types';

export const STATE_LABELS: Record<OperationState, string> = {
  proposed: 'Proposed',
  approved: 'Approved',
  executing: 'Executing',
  succeeded: 'Succeeded',
  failed: 'Failed',
  unknown_outcome: 'Unknown outcome',
  rejected: 'Rejected',
  cancelled: 'Cancelled',
};

export function stateLabel(state: string): string {
  return (STATE_LABELS as Record<string, string>)[state] ?? state;
}

export function StateBadge({ state }: { state: OperationState | string }) {
  return (
    <span
      data-testid="state-badge"
      data-state={state}
      className={`state-badge state-${state}`}
      role="status"
    >
      {stateLabel(state)}
    </span>
  );
}
