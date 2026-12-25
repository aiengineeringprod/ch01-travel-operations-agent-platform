import { ApiError } from '../api/client';

export function ProblemBanner({ error }: { error: unknown }) {
  if (!error) return null;
  const problem = error instanceof ApiError ? error.problem : null;
  const title = problem?.title ?? (error instanceof Error ? error.message : 'Something went wrong');
  const detail = problem?.detail ?? (error instanceof ApiError && !problem ? `HTTP ${error.status}` : null);
  return (
    <div className="banner banner-error" role="alert">
      <strong>{title}</strong>
      {detail && <p>{detail}</p>}
      {problem?.correlation_id && (
        <p className="muted">
          Correlation ID: <code>{problem.correlation_id}</code>
        </p>
      )}
    </div>
  );
}
