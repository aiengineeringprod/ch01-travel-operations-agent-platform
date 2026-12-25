import { useState, type FormEvent } from 'react';
import { apiRequest, ApiError } from '../api/client';
import type { DisruptionEvent } from '../api/types';
import { ProblemBanner } from './ProblemBanner';

const KINDS = ['weather', 'supplier_cancellation', 'delay', 'schedule_change'] as const;
const SEVERITIES = ['low', 'medium', 'high'] as const;

export function IngestEventForm({ onIngested }: { onIngested: (event: DisruptionEvent) => void }) {
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState({
    external_event_id: '',
    kind: 'delay' as (typeof KINDS)[number],
    supplier: '',
    affected_ref: '',
    severity: 'medium' as (typeof SEVERITIES)[number],
    location: '',
    event_time: new Date().toISOString().slice(0, 16),
    summary: '',
  });

  function set<K extends keyof typeof form>(key: K, value: (typeof form)[K]) {
    setForm((f) => ({ ...f, [key]: value }));
  }

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const event = await apiRequest<DisruptionEvent>('/v1/supplier-events', {
        method: 'POST',
        body: { ...form, event_time: new Date(form.event_time).toISOString() },
      });
      onIngested(event);
      setForm((f) => ({ ...f, external_event_id: '', summary: '' }));
    } catch (err) {
      setError(err instanceof ApiError ? err : new Error('Ingest failed'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card" aria-labelledby="ingest-heading">
      <h2 id="ingest-heading">Ingest a supplier event</h2>
      <form onSubmit={submit} className="form-grid">
        <div className="field">
          <label htmlFor="ev-ext">External event ID</label>
          <input id="ev-ext" required value={form.external_event_id} onChange={(e) => set('external_event_id', e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="ev-kind">Kind</label>
          <select id="ev-kind" value={form.kind} onChange={(e) => set('kind', e.target.value as (typeof KINDS)[number])}>
            {KINDS.map((k) => <option key={k} value={k}>{k}</option>)}
          </select>
        </div>
        <div className="field">
          <label htmlFor="ev-supplier">Supplier</label>
          <input id="ev-supplier" required value={form.supplier} onChange={(e) => set('supplier', e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="ev-ref">Affected reference</label>
          <input id="ev-ref" required value={form.affected_ref} onChange={(e) => set('affected_ref', e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="ev-sev">Severity</label>
          <select id="ev-sev" value={form.severity} onChange={(e) => set('severity', e.target.value as (typeof SEVERITIES)[number])}>
            {SEVERITIES.map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
        </div>
        <div className="field">
          <label htmlFor="ev-loc">Location</label>
          <input id="ev-loc" required value={form.location} onChange={(e) => set('location', e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="ev-time">Event time</label>
          <input id="ev-time" type="datetime-local" required value={form.event_time} onChange={(e) => set('event_time', e.target.value)} />
        </div>
        <div className="field field-wide">
          <label htmlFor="ev-summary">Summary</label>
          <textarea id="ev-summary" rows={2} required value={form.summary} onChange={(e) => set('summary', e.target.value)} />
        </div>
        <div className="field-wide">
          <button type="submit" className="btn btn-primary" disabled={busy}>{busy ? 'Ingesting...' : 'Ingest event'}</button>
        </div>
      </form>
      <ProblemBanner error={error} />
    </section>
  );
}
