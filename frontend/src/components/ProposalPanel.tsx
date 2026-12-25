import { useState, type FormEvent } from 'react';
import { apiRequest, ApiError } from '../api/client';
import type { DisruptionEvent, ProposalResponse } from '../api/types';
import { formatMinor } from '../data/format';
import { ProblemBanner } from './ProblemBanner';
import { StateBadge } from './StateBadge';

export function ProposalPanel({ events }: { events: DisruptionEvent[] }) {
  const [tripId, setTripId] = useState('');
  const [eventId, setEventId] = useState(events[0]?.id ?? '');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [result, setResult] = useState<ProposalResponse | null>(null);
  const chosen = eventId || events[0]?.id || '';

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const res = await apiRequest<ProposalResponse>(
        `/v1/trips/${encodeURIComponent(tripId.trim())}/disruptions/${encodeURIComponent(chosen)}/proposals`,
        { method: 'POST' },
      );
      setResult(res);
    } catch (err) {
      setError(err instanceof ApiError ? err : new Error('Could not build proposals'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card" aria-labelledby="proposal-heading">
      <h2 id="proposal-heading">Assess impact on a trip</h2>
      <form onSubmit={submit} className="form-grid">
        <div className="field">
          <label htmlFor="prop-trip">Trip ID</label>
          <input id="prop-trip" required value={tripId} onChange={(e) => setTripId(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="prop-event">Disruption event</label>
          <select id="prop-event" value={chosen} onChange={(e) => setEventId(e.target.value)} disabled={events.length === 0}>
            {events.map((ev) => (
              <option key={ev.id} value={ev.id}>{ev.external_event_id} ({ev.kind})</option>
            ))}
          </select>
        </div>
        <div className="field-wide">
          <button type="submit" className="btn btn-primary" disabled={busy || !chosen || tripId.trim() === ''}>
            {busy ? 'Assessing...' : 'Propose alternatives'}
          </button>
        </div>
      </form>
      <ProblemBanner error={error} />
      {result && (
        <div className="impact" role="region" aria-label="Impact summary">
          <h3>Impact: <span className="status-chip">{result.impact.severity}</span></h3>
          <p>{result.impact.summary}</p>
          <p className="small">Affected segments: {result.impact.affected_segments.join(', ') || 'none'}</p>
          {result.operation && (
            <p className="small">Proposed operation <StateBadge state={result.operation.state} /></p>
          )}
          <h4>Alternatives</h4>
          {result.alternatives.length === 0 && <p className="muted small">No alternatives found.</p>}
          <ul className="alt-list">
            {result.alternatives.map((alt) => (
              <li key={alt.id}>
                <strong>{alt.label}</strong> <span className="muted small">{alt.supplier}</span>{' '}
                {formatMinor(alt.price_minor, alt.currency)}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
