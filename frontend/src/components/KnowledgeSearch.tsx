import { useState, type FormEvent } from 'react';
import { apiRequest, ApiError, qs } from '../api/client';
import type { KnowledgeSearchResponse } from '../api/types';
import { formatDateTime } from '../data/format';
import { ProblemBanner } from './ProblemBanner';

export function KnowledgeSearch() {
  const [q, setQ] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [data, setData] = useState<KnowledgeSearchResponse | null>(null);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setData(await apiRequest<KnowledgeSearchResponse>(`/v1/knowledge/search${qs({ q: q.trim() })}`));
    } catch (err) {
      setData(null);
      setError(err instanceof ApiError ? err : new Error('Search failed'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card" aria-labelledby="kb-search-heading">
      <h2 id="kb-search-heading">Knowledge search</h2>
      <form onSubmit={submit} className="inline-form">
        <label htmlFor="kb-q" className="visually-hidden">Search query</label>
        <input id="kb-q" type="search" placeholder="e.g. refund policy" value={q} onChange={(e) => setQ(e.target.value)} />
        <button type="submit" className="btn btn-primary" disabled={busy || q.trim() === ''}>
          {busy ? 'Searching...' : 'Search'}
        </button>
      </form>
      <ProblemBanner error={error} />
      {data && data.results.length === 0 && <p className="muted">No matching chunks.</p>}
      {data && data.results.length > 0 && (
        <ol className="cited-results">
          {data.results.map((r) => (
            <li key={r.chunk_id} className="cited-result">
              <cite>{r.title}</cite> <span className="small muted">source: {r.source}, observed {formatDateTime(r.observed_at)}, score {r.score.toFixed(2)}</span>
              {/* Retrieved text is data, never HTML. */}
              <blockquote>{r.snippet}</blockquote>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
