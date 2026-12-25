import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { apiRequest } from '../api/client';
import { useAsync } from '../api/useAsync';
import type { MetricsSummary } from '../api/types';
import { AnimatedCounter } from '../components/AnimatedCounter';
import { ArchDiagram } from '../components/ArchDiagram';
import { ProblemBanner } from '../components/ProblemBanner';
import { PageHeader } from '../components/PageHeader';
import { stateLabel } from '../components/StateBadge';

export function DashboardPage() {
  const metrics = useAsync(() => apiRequest<MetricsSummary>('/v1/metrics/summary'), []);
  const m = metrics.data;
  const chartData = m
    ? Object.entries(m.operations_by_state).map(([state, count]) => ({ state: stateLabel(state), count }))
    : [];

  return (
    <>
      <PageHeader title="Dashboard" subtitle="Live counts from the orchestrator and ledger." />
      <ProblemBanner error={metrics.error} />
      {metrics.loading && <p className="muted">Loading metrics...</p>}
      {m && (
        <>
          <section className="stat-grid" aria-label="Summary counters">
            <AnimatedCounter value={m.trips_total} label="Trips" testId="counter-trips" />
            <AnimatedCounter value={m.approvals_total} label="Approvals" testId="counter-approvals" />
            <AnimatedCounter value={m.policy_denials} label="Policy denials" testId="counter-denials" />
            <AnimatedCounter value={m.unknown_outcomes} label="Unknown outcomes" testId="counter-unknown" />
          </section>
          <section className="card">
            <h2>Operations by state</h2>
            <div className="chart-box">
              <ResponsiveContainer width="100%" height={260}>
                <BarChart data={chartData} margin={{ top: 8, right: 16, left: 0, bottom: 8 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#d9e2e7" />
                  <XAxis dataKey="state" tick={{ fontSize: 12 }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                  <Tooltip />
                  <Bar dataKey="count" name="Operations" fill="#2f6f8f" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </section>
        </>
      )}
      <section>
        <h2>How a request flows</h2>
        <ArchDiagram />
      </section>
    </>
  );
}
