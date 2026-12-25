import type { TripBrief } from '../api/types';
import { formatDate, formatMinor } from '../data/format';

export function BriefPanel({ brief }: { brief: TripBrief }) {
  return (
    <section className="card" aria-labelledby="brief-heading">
      <h2 id="brief-heading">Typed trip brief</h2>
      <dl className="brief-grid">
        <dt>Origin</dt>
        <dd>{brief.origin}</dd>
        <dt>Destinations</dt>
        <dd>{brief.destinations.join(', ') || '-'}</dd>
        <dt>Dates</dt>
        <dd>{formatDate(brief.depart_on)} to {formatDate(brief.return_on)}</dd>
        <dt>Travelers</dt>
        <dd>{brief.travelers}</dd>
        <dt>Budget</dt>
        <dd>{formatMinor(brief.budget_minor, brief.currency)}</dd>
        <dt>Accessibility</dt>
        <dd>{brief.accessibility_needs.join(', ') || 'None stated'}</dd>
      </dl>
      <h3>Unknowns</h3>
      {brief.unknowns.length === 0 ? (
        <p className="muted small">No unknowns were recorded for this brief.</p>
      ) : (
        <ul className="unknowns">
          {brief.unknowns.map((u) => (
            <li key={u}>{u}</li>
          ))}
        </ul>
      )}
    </section>
  );
}
