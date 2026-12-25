import { useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router';
import { apiRequest, ApiError, qs } from '../api/client';
import { useAsync } from '../api/useAsync';
import { useAuth } from '../api/auth';
import { canCreateTrip } from '../api/permissions';
import type { Page, TripDetail } from '../api/types';
import { PageHeader } from '../components/PageHeader';
import { Pagination } from '../components/Pagination';
import { ProblemBanner } from '../components/ProblemBanner';
import { formatDateTime } from '../data/format';

export const EXAMPLE_REQUEST =
  'Book a 3-night trip from Seattle to Chicago for two travelers departing 2027-03-10, ' +
  'budget 2,000 USD, aisle seat and step-free access needed. Keep it under policy.';

const PAGE_SIZE = 10;

export function RequestsPage() {
  const navigate = useNavigate();
  const { role } = useAuth();
  const [text, setText] = useState(EXAMPLE_REQUEST);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [offset, setOffset] = useState(0);
  const trips = useAsync(
    () => apiRequest<Page<TripDetail>>(`/v1/trips${qs({ limit: PAGE_SIZE, offset })}`),
    [offset],
  );
  const allowed = role === null || canCreateTrip(role);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const trip = await apiRequest<TripDetail>('/v1/trips/plan', {
        method: 'POST',
        body: { request_text: text },
      });
      navigate(`/trips/${trip.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err : new Error('Could not plan the trip'));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <>
      <PageHeader title="Trip Requests" subtitle="Describe the trip in plain language. The planner returns a typed brief and options." />
      <section className="card">
        <h2>New request</h2>
        {!allowed && <p className="banner">Your role cannot create trip requests.</p>}
        <form onSubmit={submit} className="stack">
          <label htmlFor="request-text">Trip request</label>
          <textarea
            id="request-text"
            rows={5}
            value={text}
            onChange={(e) => setText(e.target.value)}
            disabled={!allowed || submitting}
            required
          />
          <div>
            <button type="submit" className="btn btn-primary" disabled={!allowed || submitting || text.trim() === ''}>
              {submitting ? 'Planning...' : 'Plan trip'}
            </button>
          </div>
        </form>
        <ProblemBanner error={error} />
      </section>
      <section aria-labelledby="recent-heading">
        <h2 id="recent-heading">Recent trips</h2>
        <ProblemBanner error={trips.error} />
        {trips.loading && <p className="muted">Loading trips...</p>}
        {trips.data && trips.data.items.length === 0 && <p className="muted">No trips yet.</p>}
        {trips.data && trips.data.items.length > 0 && (
          <ul className="trip-list">
            {trips.data.items.map((trip) => (
              <li key={trip.id} className="card trip-row">
                <Link to={`/trips/${trip.id}`}>
                  {trip.brief.origin} to {trip.brief.destinations.join(', ') || 'TBD'}
                </Link>
                <span className="small muted">Status: {trip.status}</span>
                <span className="small muted">Updated {formatDateTime(trip.updated_at)}</span>
              </li>
            ))}
          </ul>
        )}
        {trips.data && (
          <Pagination offset={trips.data.offset} limit={trips.data.limit} total={trips.data.total} onChange={setOffset} />
        )}
      </section>
    </>
  );
}
