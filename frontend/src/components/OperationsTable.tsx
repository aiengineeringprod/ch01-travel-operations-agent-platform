import type { OperationOut } from '../api/types';
import { formatDateTime, formatMinor } from '../data/format';
import { canReconcile, canRequestCancel } from '../api/permissions';
import { useAuth } from '../api/auth';
import { StateBadge } from './StateBadge';

interface Props {
  operations: OperationOut[];
  onReconcile?: (op: OperationOut) => void;
  onCancelRequest?: (op: OperationOut) => void;
  busyId?: string | null;
}

export function OperationsTable({ operations, onReconcile, onCancelRequest, busyId }: Props) {
  const { role } = useAuth();
  if (operations.length === 0) return <p className="muted">No operations.</p>;
  return (
    <div className="table-wrap">
      <table className="data-table">
        <caption className="visually-hidden">Operations</caption>
        <thead>
          <tr>
            <th scope="col">Operation</th>
            <th scope="col">Type</th>
            <th scope="col">State</th>
            <th scope="col">Amount</th>
            <th scope="col">Updated</th>
            <th scope="col">Actions</th>
          </tr>
        </thead>
        <tbody>
          {operations.map((op) => {
            const showReconcile = !!onReconcile && op.state === 'unknown_outcome' && canReconcile(role);
            const showCancel =
              !!onCancelRequest && op.type === 'book' && op.state === 'succeeded' && canRequestCancel(role);
            return (
              <tr key={op.id}>
                <td><code>{op.id.slice(0, 8)}</code></td>
                <td>{op.type}</td>
                <td><StateBadge state={op.state} /></td>
                <td>{formatMinor(op.amount_minor, op.currency)}</td>
                <td className="small">{formatDateTime(op.updated_at)}</td>
                <td className="row-actions">
                  {showReconcile && (
                    <button type="button" className="btn" disabled={busyId === op.id} onClick={() => onReconcile?.(op)}>
                      Reconcile
                    </button>
                  )}
                  {showCancel && (
                    <button type="button" className="btn" disabled={busyId === op.id} onClick={() => onCancelRequest?.(op)}>
                      Request cancel
                    </button>
                  )}
                  {op.failure_reason && <span className="small muted">{op.failure_reason}</span>}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
