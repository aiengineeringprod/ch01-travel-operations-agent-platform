import { useState } from 'react';
import { apiRequest, qs } from '../api/client';
import { useAsync } from '../api/useAsync';
import { useAuth } from '../api/auth';
import { canIngestEvents } from '../api/permissions';
import type { DisruptionEvent, Page } from '../api/types';
import { IngestEventForm } from '../components/IngestEventForm';
import { PageHeader } from '../components/PageHeader';
import { Pagination } from '../components/Pagination';
import { ProblemBanner } from '../components/ProblemBanner';
import { ProposalPanel } from '../components/ProposalPanel';
import { formatDateTime } from '../data/format';

const PAGE_SIZE = 20;

export function DisruptionsPage() {
  const { role } = useAuth();
  const [offset, setOffset] = useState(0);
  const events = useAsync(
    () => apiRequest<Page<DisruptionEvent>>(`/v1/supplier-events${qs({ limit: PAGE_SIZE, offset })}`),
    [offset],
  );
  const items = events.data?.items ?? [];

  return (
    <>
      <PageHeader title="Disruptions" subtitle="Supplier events and the trips they affect." />
      <ProblemBanner error={events.error} />
      {events.data && (
        <section className="card" aria-labelledby="events-heading">
          <h2 id="events-heading">Supplier events</h2>
          {items.length === 0 && <p className="muted">No supplier events ingested.</p>}
          <ul className="card-list">
            {items.map((ev) => (
              <li key={ev.id} className="row-card">
                <div>
                  <strong>{ev.external_event_id}</strong> <span className="kind-tag">{ev.kind}</span>{' '}
                  <span className={`severity sev-${ev.severity}`}>{ev.severity}</span>
                  <p className="small">{ev.summary}</p>
                  <p className="small muted">
                    {ev.supplier} · {ev.location} · {formatDateTime(ev.event_time)}
                  </p>
                </div>
              </li>
            ))}
          </ul>
          <Pagination offset={events.data.offset} limit={events.data.limit} total={events.data.total} onChange={setOffset} />
        </section>
      )}
      {canIngestEvents(role) ? (
        <IngestEventForm onIngested={() => events.reload()} />
      ) : (
        role && <p className="muted">Only supervisors can ingest supplier events.</p>
      )}
      <ProposalPanel events={items} />
    </>
  );
}
