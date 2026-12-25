import { useState } from 'react';
import { useParams } from 'react-router';
import { apiRequest, ApiError, newIdempotencyKey } from '../api/client';
import { useAsync } from '../api/useAsync';
import { useAuth } from '../api/auth';
import { canSelectOption } from '../api/permissions';
import type { OperationOut, OptionOut, TimelineResponse, TripDetail } from '../api/types';
import { BriefPanel } from '../components/BriefPanel';
import { OperationsTable } from '../components/OperationsTable';
import { OptionCard } from '../components/OptionCard';
import { PageHeader } from '../components/PageHeader';
import { ProblemBanner } from '../components/ProblemBanner';
import { Stepper } from '../components/Stepper';
import { StateBadge } from '../components/StateBadge';
import { Timeline } from '../components/Timeline';
import { currentStepIndex } from '../data/workflow';

export function TripDetailPage() {
  const { id = '' } = useParams();
  const { role } = useAuth();
  const trip = useAsync(() => apiRequest<TripDetail>(`/v1/trips/${encodeURIComponent(id)}`), [id]);
  const timeline = useAsync(
    () => apiRequest<TimelineResponse>(`/v1/trips/${encodeURIComponent(id)}/timeline`),
    [id, trip.data?.updated_at],
  );
  const [busyOption, setBusyOption] = useState<string | null>(null);
  const [actionError, setActionError] = useState<unknown>(null);
  const [lastOperation, setLastOperation] = useState<OperationOut | null>(null);

  async function select(option: OptionOut) {
    setBusyOption(option.id);
    setActionError(null);
    try {
      const op = await apiRequest<OperationOut>(
        `/v1/trips/${encodeURIComponent(id)}/options/${encodeURIComponent(option.id)}/select`,
        { method: 'POST', headers: { 'Idempotency-Key': newIdempotencyKey() } },
      );
      setLastOperation(op);
      trip.reload();
      timeline.reload();
    } catch (err) {
      setActionError(err instanceof ApiError ? err : new Error('Selection failed'));
    } finally {
      setBusyOption(null);
    }
  }

  if (trip.loading && !trip.data) return <p className="muted">Loading trip...</p>;
  if (trip.error && !trip.data) return <ProblemBanner error={trip.error} />;
  const t = trip.data;
  if (!t) return null;

  return (
    <>
      <PageHeader
        title={`Trip ${t.id.slice(0, 8)}`}
        subtitle={`Owner ${t.owner_id} · tenant ${t.tenant_id}`}
        actions={<span className="status-chip">Status: {t.status.replace(/_/g, ' ')}</span>}
      />
      <ProblemBanner error={actionError} />
      {lastOperation && (
        <div className="banner banner-info" role="status">
          Selection recorded. Operation <code>{lastOperation.id.slice(0, 8)}</code> is{' '}
          <StateBadge state={lastOperation.state} />
        </div>
      )}
      <Stepper current={currentStepIndex(t.status)} />
      <div className="two-col">
        <BriefPanel brief={t.brief} />
        <section aria-labelledby="evidence-heading" className="card">
          <h2 id="evidence-heading">Evidence</h2>
          {t.evidence.length === 0 && <p className="muted">No evidence retrieved.</p>}
          <ul className="evidence-list">
            {t.evidence.map((ev) => (
              <li key={ev.chunk_id}>
                <strong>{ev.title}</strong> <span className="small muted">({ev.source})</span>
                {/* Snippets are untrusted supplier text: rendered as plain text only. */}
                <p className="snippet">{ev.snippet}</p>
              </li>
            ))}
          </ul>
        </section>
      </div>
      <section aria-labelledby="options-heading">
        <h2 id="options-heading">Options</h2>
        {t.options.length === 0 && <p className="muted">No options yet.</p>}
        <div className="option-grid">
          {t.options.map((opt) => (
            <OptionCard
              key={opt.id}
              option={opt}
              canSelect={canSelectOption(role)}
              busy={busyOption === opt.id}
              onSelect={select}
            />
          ))}
        </div>
      </section>
      <section aria-labelledby="ops-heading">
        <h2 id="ops-heading">Operations</h2>
        <OperationsTable operations={t.operations} />
      </section>
      <section aria-labelledby="timeline-heading" className="card">
        <h2 id="timeline-heading">Timeline</h2>
        <ProblemBanner error={timeline.error} />
        {timeline.data && <Timeline events={timeline.data.events} />}
      </section>
    </>
  );
}
