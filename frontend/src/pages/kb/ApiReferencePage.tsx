import { useMemo, useState } from 'react';
import { apiRequest } from '../../api/client';
import { useAsync } from '../../api/useAsync';
import { summarizeOpenApi, type OpenApiDoc } from '../../api/openapi';
import { PageHeader } from '../../components/PageHeader';
import { ProblemBanner } from '../../components/ProblemBanner';

export function ApiReferencePage() {
  const spec = useAsync(() => apiRequest<OpenApiDoc>('/openapi.json', { redirectOn401: false }), []);
  const [filter, setFilter] = useState('');
  const rows = useMemo(() => (spec.data ? summarizeOpenApi(spec.data) : []), [spec.data]);
  const visible = rows.filter((r) => r.path.toLowerCase().includes(filter.trim().toLowerCase()));

  return (
    <>
      <PageHeader
        title="API Reference"
        subtitle="Read live from the backend OpenAPI document. Base URL for examples: http://localhost:3001/api"
      />
      <ProblemBanner error={spec.error} />
      {spec.loading && <p className="muted">Loading OpenAPI document...</p>}
      <div className="field">
        <label htmlFor="api-filter">Filter by path</label>
        <input id="api-filter" type="search" value={filter} onChange={(e) => setFilter(e.target.value)} placeholder="/v1/trips" />
      </div>
      <p className="small muted">{visible.length} of {rows.length} operations shown</p>
      <ul className="endpoint-list">
        {visible.map((r) => (
          <li key={`${r.method} ${r.path}`} className="card endpoint">
            <div className="endpoint-head">
              <span className={`method method-${r.method.toLowerCase()}`}>{r.method}</span>
              <code className="endpoint-path">{r.path}</code>
              <span className="small muted">{r.summary}</span>
            </div>
            <dl className="endpoint-meta small">
              <dt>Auth</dt>
              <dd>{r.auth}</dd>
              <dt>Parameters</dt>
              <dd>{r.params.join(', ') || 'none'}</dd>
              <dt>Request body</dt>
              <dd>{r.bodySchema ?? 'none'}</dd>
              <dt>Responses</dt>
              <dd>{r.responseCodes.join(', ') || 'none'}</dd>
            </dl>
            <pre className="code-block"><code>{r.curl}</code></pre>
          </li>
        ))}
      </ul>
      <section className="card" aria-labelledby="swagger-heading">
        <h2 id="swagger-heading">Interactive docs</h2>
        <p className="small muted">Swagger UI served by the backend at /api/docs.</p>
        <iframe className="swagger-frame" src="/api/docs" title="Swagger UI" />
        <p className="small"><a href="/api/docs" target="_blank" rel="noreferrer">Open Swagger UI in a new tab</a></p>
      </section>
    </>
  );
}
