import { useState } from 'react';
import { apiRequest, qs } from '../api/client';
import { useAsync } from '../api/useAsync';
import { useAuth } from '../api/auth';
import { canSeeAudit } from '../api/permissions';
import type { AuditRow, Page } from '../api/types';
import { PageHeader } from '../components/PageHeader';
import { Pagination } from '../components/Pagination';
import { ProblemBanner } from '../components/ProblemBanner';
import { formatDateTime } from '../data/format';

const PAGE_SIZE = 25;

export function AuditPage() {
  const { role } = useAuth();
  const [offset, setOffset] = useState(0);
  const allowed = role === null || canSeeAudit(role);
  const audit = useAsync(
    () => apiRequest<Page<AuditRow>>(`/v1/audit${qs({ limit: PAGE_SIZE, offset })}`),
    [offset, allowed],
  );

  return (
    <>
      <PageHeader title="Audit" subtitle="Every policy decision and approval, with the trace that produced it." />
      {!allowed && <p className="banner">Audit is limited to supervisors.</p>}
      {allowed && <ProblemBanner error={audit.error} />}
      {allowed && audit.loading && !audit.data && <p className="muted">Loading audit events...</p>}
      {allowed && audit.data && (
        <>
          <div className="table-wrap">
            <table className="data-table">
              <caption className="visually-hidden">Audit events</caption>
              <thead>
                <tr>
                  <th scope="col">Time</th>
                  <th scope="col">Actor</th>
                  <th scope="col">Action</th>
                  <th scope="col">Resource</th>
                  <th scope="col">Policy decision</th>
                  <th scope="col">Approval</th>
                  <th scope="col">Outcome</th>
                  <th scope="col">Trace</th>
                </tr>
              </thead>
              <tbody>
                {audit.data.items.map((row) => (
                  <tr key={row.id}>
                    <td className="small">{formatDateTime(row.at)}</td>
                    <td>{row.actor_id}</td>
                    <td>{row.action}</td>
                    <td className="small">{row.resource_type} <code>{row.resource_id.slice(0, 8)}</code></td>
                    <td><span className={`policy-badge policy-${row.policy_decision}`}>{row.policy_decision}</span></td>
                    <td>{row.approval_id ? <code>{row.approval_id.slice(0, 8)}</code> : '-'}</td>
                    <td>{row.outcome}</td>
                    <td><code className="small">{row.trace_id.slice(0, 12)}</code></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <Pagination offset={audit.data.offset} limit={audit.data.limit} total={audit.data.total} onChange={setOffset} />
        </>
      )}
    </>
  );
}
