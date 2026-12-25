import type { OptionOut } from '../api/types';
import { formatDateTime, formatMinor } from '../data/format';

export const POLICY_LABELS: Record<OptionOut['policy_status'], string> = {
  compliant: 'Compliant',
  violation: 'Policy violation',
  needs_review: 'Needs review',
};

export function ConfidenceBar({ value }: { value: number }) {
  const pct = Math.round(Math.max(0, Math.min(1, value)) * 100);
  return (
    <div className="confidence" aria-label={`Confidence ${pct}%`}>
      <div className="confidence-track">
        <div className="confidence-fill" style={{ width: `${pct}%` }} />
      </div>
      <span className="small muted">{pct}% confidence</span>
    </div>
  );
}

interface OptionCardProps {
  option: OptionOut;
  canSelect: boolean;
  busy: boolean;
  onSelect: (option: OptionOut) => void;
}

export function OptionCard({ option, canSelect, busy, onSelect }: OptionCardProps) {
  return (
    <article className="card option-card" aria-labelledby={`opt-${option.id}`}>
      <header className="option-head">
        <span className="kind-tag">{option.kind}</span>
        <h3 id={`opt-${option.id}`}>{option.label}</h3>
        <span className={`policy-badge policy-${option.policy_status}`}>{POLICY_LABELS[option.policy_status]}</span>
      </header>
      <p className="price">{formatMinor(option.price_minor, option.currency)}</p>
      <p className="small">
        Supplier: {option.supplier} <span className="muted">({option.supplier_ref})</span>
      </p>
      <p className="small muted">
        Citation: {option.citation} &middot; observed {formatDateTime(option.observed_at)}
      </p>
      <ConfidenceBar value={option.confidence} />
      <p className="small"><strong>Uncertainty:</strong> {option.uncertainty}</p>
      {option.policy_notes.length > 0 && (
        <ul className="small policy-notes">
          {option.policy_notes.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      )}
      {canSelect && (
        <button
          type="button"
          className="btn btn-primary"
          disabled={busy || option.policy_status === 'violation'}
          onClick={() => onSelect(option)}
        >
          {busy ? 'Selecting...' : 'Select this option'}
        </button>
      )}
    </article>
  );
}
