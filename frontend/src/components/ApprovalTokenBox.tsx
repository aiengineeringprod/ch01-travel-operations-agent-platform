import { formatDateTime } from '../data/format';

export function ApprovalTokenBox({
  token,
  expiresAt,
  operationId,
  onDismiss,
  onExecute,
  executing = false,
}: {
  token: string;
  expiresAt: string;
  operationId: string;
  onDismiss: () => void;
  /** Present when approve and execute are separate steps (FEATURE_ONE_CLICK_EXECUTE OFF). */
  onExecute?: () => void;
  executing?: boolean;
}) {
  return (
    <section className="banner banner-token" role="status" aria-labelledby="token-title">
      <div className="token-head">
        <h2 id="token-title">Single-use approval token</h2>
        <button type="button" className="btn btn-ghost" onClick={onDismiss} aria-label="Dismiss approval token">
          Dismiss
        </button>
      </div>
      <p className="small">
        This token is bound to the exact action and amount of operation <code>{operationId.slice(0, 8)}</code>, is
        consumed on first use, and expires {formatDateTime(expiresAt)}. It is shown once and is not stored.
      </p>
      <code className="token-value" data-testid="approval-token">{token}</code>
      {onExecute && (
        <div className="token-execute">
          <p className="small muted">Approval is recorded. Execution is a separate step: it consumes this token once.</p>
          <button type="button" className="btn btn-primary" onClick={onExecute} disabled={executing}>
            {executing ? 'Executing...' : 'Execute with this token'}
          </button>
        </div>
      )}
    </section>
  );
}
