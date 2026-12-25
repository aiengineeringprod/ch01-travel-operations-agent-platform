import { PageHeader } from '../../components/PageHeader';

export function AboutPage() {
  return (
    <>
      <PageHeader title="About this Project" subtitle="Intelligent Travel Operations Platform" />
      <section className="card prose">
        <h2>Purpose</h2>
        <p>
          A companion project for the book chapter on agentic AI engineering. It shows how a travel request becomes a
          typed brief, retrieved evidence, options, a policy check, a human approval, and a sandbox booking with an
          auditable ledger.
        </p>
        <h2>Chapter</h2>
        <p>Chapter 01 — Mastering Agentic AI Engineering.</p>
        <h2>Scope</h2>
        <ul>
          <li>Trip planning, option selection, approval gate, sandbox booking, verification and ledger.</li>
          <li>Disruption ingestion, impact proposals, and alternatives.</li>
          <li>Audit trail, metrics, knowledge ingestion and cited search.</li>
        </ul>
        <h2>Non-goals</h2>
        <ul>
          <li>Real travel bookings or real payments.</li>
          <li>Production-grade identity; the dev personas stand in for OIDC.</li>
          <li>Live supplier integrations of any kind.</li>
        </ul>
        <h2>Production readiness</h2>
        <table className="data-table">
          <caption className="visually-hidden">Production readiness</caption>
          <thead>
            <tr><th scope="col">Item</th><th scope="col">Status</th></tr>
          </thead>
          <tbody>
            <tr><td>Deployed to Azure</td><td>No. Target architecture only.</td></tr>
            <tr><td>Live suppliers contacted</td><td>Never. Sandbox fixtures only.</td></tr>
            <tr><td>Supplier data</td><td>Deterministic fixtures, so results repeat.</td></tr>
            <tr><td>Payments</td><td>No real payments. Bookings are simulated.</td></tr>
            <tr><td>Authentication</td><td>Development personas and bearer tokens, not production identity.</td></tr>
          </tbody>
        </table>
      </section>
    </>
  );
}
