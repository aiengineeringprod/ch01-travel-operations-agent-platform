import { useState } from 'react';
import { apiRequest, ApiError, qs } from '../api/client';
import { useAsync } from '../api/useAsync';
import { useAuth } from '../api/auth';
import { canRunIngestion } from '../api/permissions';
import type { Page, RunOut } from '../api/types';
import { KnowledgeSearch } from '../components/KnowledgeSearch';
import { PageHeader } from '../components/PageHeader';
import { Pagination } from '../components/Pagination';
import { ProblemBanner } from '../components/ProblemBanner';
import { formatDateTime } from '../data/format';

const PAGE_SIZE = 10;

export function IngestionPage() {
  const { role } = useAuth();
  const [offset, setOffset] = useState(0);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const runs = useAsync(
    () => apiRequest<Page<RunOut>>(`/v1/ingestion/runs${qs({ limit: PAGE_SIZE, offset })}`),
    [offset],
  );

  async function startRun() {
    setStarting(true);
    setError(null);
    try {
      await apiRequest<RunOut>('/v1/ingestion/runs', { method: 'POST' });
      runs.reload();
    } catch (err) {
      setError(err instanceof ApiError ? err : new Error('Could not start ingestion'));
    } finally {
      setStarting(false);
    }
  }

  return (
    <>
      <PageHeader
        title="Ingestion"
        subtitle="Knowledge documents are chunked and embedded. Search results cite their source."
        actions={
          canRunIngestion(role) ? (
            <button type="button" className="btn btn-primary" disabled={starting} onClick={startRun}>
              {starting ? 'Starting...' : 'Start ingestion run'}
            </button>
          ) : undefined
        }
      />
      <ProblemBanner error={error} />
      <ProblemBanner error={runs.error} />
      {runs.data && (
        <section className="card" aria-labelledby="runs-heading">
          <h2 id="runs-heading">Runs</h2>
          {runs.data.items.length === 0 && <p className="muted">No ingestion runs yet.</p>}
          {runs.data.items.length > 0 && (
            <div className="table-wrap">
              <table className="data-table">
                <caption className="visually-hidden">Ingestion runs</caption>
                <thead>
                  <tr>
                    <th scope="col">Run</th>
                    <th scope="col">Status</th>
                    <th scope="col">Documents</th>
                    <th scope="col">Chunks</th>
                    <th scope="col">Embedder</th>
                    <th scope="col">Started</th>
                    <th scope="col">Finished</th>
                  </tr>
                </thead>
                <tbody>
                  {runs.data.items.map((r) => (
                    <tr key={r.id}>
                      <td><code>{r.id.slice(0, 8)}</code></td>
                      <td>{r.status}</td>
                      <td>{r.documents}</td>
                      <td>{r.chunks}</td>
                      <td className="small">{r.embedder}</td>
                      <td className="small">{formatDateTime(r.started_at)}</td>
                      <td className="small">{formatDateTime(r.finished_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <Pagination offset={runs.data.offset} limit={runs.data.limit} total={runs.data.total} onChange={setOffset} />
        </section>
      )}
      <KnowledgeSearch />
    </>
  );
}
