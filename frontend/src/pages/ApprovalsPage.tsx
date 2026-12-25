import { useState } from 'react';
import { apiRequest, ApiError, qs } from '../api/client';
import { useAsync } from '../api/useAsync';
import { useAuth } from '../api/auth';
import { canApprove } from '../api/permissions';
import { flagOn, useFeatures } from '../api/features';
import type { ApprovalRow, ApproveResponse, Page, OperationOut } from '../api/types';
import { ApprovalGate } from '../components/ApprovalGate';
import { ApprovalTokenBox } from '../components/ApprovalTokenBox';
import { PageHeader } from '../components/PageHeader';
import { ProblemBanner } from '../components/ProblemBanner';
import { StateBadge } from '../components/StateBadge';
import { formatDateTime, formatMinor } from '../data/format';

interface IssuedToken {
  token: string;
  expiresAt: string;
  operationId: string;
}

export function ApprovalsPage() {
  const { role } = useAuth();
  const approvals = useAsync(() => apiRequest<Page<ApprovalRow>>(`/v1/approvals${qs({ limit: 50 })}`), []);
  const proposed = useAsync(
    () => apiRequest<Page<OperationOut>>(`/v1/operations${qs({ limit: 50 })}`).then((page) => ({
      ...page,
      items: page.items.filter((op) => op.state === 'proposed'),
    })),
    [],
  );
  const features = useFeatures();
  const oneClick = flagOn(features.data, 'ONE_CLICK_EXECUTE');
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [issued, setIssued] = useState<IssuedToken | null>(null);
  const [executed, setExecuted] = useState<string | null>(null);

  async function executeWith(operationId: string, token: string) {
    await apiRequest<OperationOut>(`/v1/operations/${encodeURIComponent(operationId)}/execute`, {
      method: 'POST',
      body: { approval_token: token },
    });
  }

  // Default (FEATURE_ONE_CLICK_EXECUTE OFF): approve issues the token and stops. Execute is a separate, explicit step.
  // With the flag ON: approve and execute happen in one click, as in phase 1.
  async function approve(op: OperationOut) {
    setBusyId(op.id);
    setError(null);
    setExecuted(null);
    try {
      const res = await apiRequest<ApproveResponse>(`/v1/operations/${encodeURIComponent(op.id)}/approve`, {
        method: 'POST',
      });
      setIssued({ token: res.approval_token, expiresAt: res.approval_expires_at, operationId: op.id });
      if (oneClick) {
        await executeWith(op.id, res.approval_token);
        setExecuted(op.id);
      }
      approvals.reload();
      proposed.reload();
    } catch (err) {
      setError(err instanceof ApiError ? err : new Error('Approval failed'));
    } finally {
      setBusyId(null);
    }
  }

  async function executeIssued() {
    if (!issued) return;
    setBusyId(issued.operationId);
    setError(null);
    try {
      await executeWith(issued.operationId, issued.token);
      setExecuted(issued.operationId);
      approvals.reload();
      proposed.reload();
    } catch (err) {
      setError(err instanceof ApiError ? err : new Error('Execution failed'));
    } finally {
      setBusyId(null);
    }
  }

  const pending = proposed.data?.items ?? [];

  return (
    <>
      <PageHeader title="Approvals" subtitle="Proposed operations wait here until an authorized actor approves them." />
      <ProblemBanner error={error} />
      <ProblemBanner error={approvals.error} />
      <ApprovalGate open={issued !== null} />
      <p className="small muted" data-testid="approval-mode">
        {oneClick
          ? 'Mode: one-click (FEATURE_ONE_CLICK_EXECUTE is ON). Approve also executes.'
          : 'Mode: approve, then execute (FEATURE_ONE_CLICK_EXECUTE is OFF). Execution is a separate step.'}
      </p>
      {issued && (
        <ApprovalTokenBox
          token={issued.token}
          expiresAt={issued.expiresAt}
          operationId={issued.operationId}
          onDismiss={() => setIssued(null)}
          onExecute={!oneClick && executed !== issued.operationId ? executeIssued : undefined}
          executing={busyId === issued.operationId}
        />
      )}
      {issued && executed === issued.operationId && <p className="small" role="status">Operation executed with the approval token.</p>}
      <section aria-labelledby="pending-heading">
        <h2 id="pending-heading">Pending approval</h2>
        {pending.length === 0 && <p className="muted">Nothing is waiting for approval.</p>}
        <ul className="card-list">
          {pending.map((op) => (
            <li key={op.id} className="card row-card">
              <div>
                <strong>{op.type}</strong> <code>{op.id.slice(0, 8)}</code>
                <p className="small muted">
                  {formatMinor(op.amount_minor, op.currency)} · created {formatDateTime(op.created_at)}
                </p>
              </div>
              <StateBadge state={op.state} />
              {canApprove(role) && (
                <button type="button" className="btn btn-primary" disabled={busyId === op.id} onClick={() => approve(op)}>
                  {busyId === op.id ? 'Approving...' : 'Approve'}
                </button>
              )}
            </li>
          ))}
        </ul>
      </section>
      <section aria-labelledby="history-heading">
        <h2 id="history-heading">Approval records</h2>
        {approvals.data && approvals.data.items.length === 0 && <p className="muted">No approvals yet.</p>}
        {approvals.data && approvals.data.items.length > 0 && (
          <div className="table-wrap">
            <table className="data-table">
              <caption className="visually-hidden">Approval records</caption>
              <thead>
                <tr>
                  <th scope="col">Approval</th>
                  <th scope="col">Action</th>
                  <th scope="col">Amount</th>
                  <th scope="col">Approver</th>
                  <th scope="col">Expires</th>
                  <th scope="col">Consumed</th>
                </tr>
              </thead>
              <tbody>
                {approvals.data.items.map((a) => (
                  <tr key={a.approval_id}>
                    <td><code>{a.approval_id.slice(0, 8)}</code></td>
                    <td>{a.action}</td>
                    <td>{formatMinor(a.amount_minor, a.currency)}</td>
                    <td>{a.approver_id}</td>
                    <td className="small">{formatDateTime(a.expires_at)}</td>
                    <td className="small">{a.consumed_at ? formatDateTime(a.consumed_at) : 'Pending'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
