/** Animated gate: the approval token opens the gate; the booking may only pass once. */
export function ApprovalGate({ open }: { open: boolean }) {
  return (
    <figure className={open ? 'gate gate-open' : 'gate'} aria-label={open ? 'Approval gate open' : 'Approval gate closed'}>
      <svg viewBox="0 0 240 120" role="img" aria-hidden="true" className="gate-svg">
        <rect x="8" y="10" width="224" height="100" rx="10" className="gate-frame" />
        <rect x="40" y="28" width="60" height="72" className="gate-door gate-door-left" />
        <rect x="140" y="28" width="60" height="72" className="gate-door gate-door-right" />
        <circle cx="120" cy="64" r="8" className="gate-lock" />
      </svg>
      <figcaption className="small muted">
        {open ? 'Token issued: one use, bound to this action and amount.' : 'Waiting for approval.'}
      </figcaption>
    </figure>
  );
}
