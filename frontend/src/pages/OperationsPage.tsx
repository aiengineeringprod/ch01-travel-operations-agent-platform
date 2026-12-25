import { useState } from 'react';
import { apiRequest, ApiError, newIdempotencyKey, qs } from '../api/client';
import { useAsync } from '../api/useAsync';
import type { OperationOut, Page } from '../api/types';
import { OperationsTable } from '../components/OperationsTable';
import { PageHeader } from '../components/PageHeader';
import { Pagination } from '../components/Pagination';
import { ProblemBanner } from '../components/ProblemBanner';

const PAGE_SIZE = 20;

export function OperationsPage() {
  const [offset, setOffset] = useState(0);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);
  const ops = useAsync(
    () => apiRequest<Page<OperationOut>>(`/v1/operations${qs({ limit: PAGE_SIZE, offset })}`),
    [offset],
  );

  async function run(op: OperationOut, action: 'reconcile' | 'cancel-request') {
    setBusyId(op.id);
    setError(null);
    try {
      const headers = action === 'cancel-request' ? { 'Idempotency-Key': newIdempotencyKey() } : undefined;
      await apiRequest<OperationOut>(`/v1/operations/${encodeURIComponent(op.id)}/${action}`, {
        method: 'POST',
        headers,
      });
      ops.reload();
    } catch (err) {
      setError(err instanceof ApiError ? err : new Error(`Could not ${action}`));
    } finally {
      setBusyId(null);
    }
  }

  return (
    <>
      <PageHeader
        title="Operations"
        subtitle="Every booking, cancel and rebook attempt. Unknown outcomes must be reconciled before anything else happens."
      />
      <ProblemBanner error={error} />
      <ProblemBanner error={ops.error} />
      {ops.loading && !ops.data && <p className="muted">Loading operations...</p>}
      {ops.data && (
        <>
          <OperationsTable
            operations={ops.data.items}
            busyId={busyId}
            onReconcile={(op) => run(op, 'reconcile')}
            onCancelRequest={(op) => run(op, 'cancel-request')}
          />
          <Pagination offset={ops.data.offset} limit={ops.data.limit} total={ops.data.total} onChange={setOffset} />
        </>
      )}
    </>
  );
}
