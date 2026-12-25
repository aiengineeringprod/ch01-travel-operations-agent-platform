import { WORKFLOW_STEPS } from '../data/workflow';

export function Stepper({ current }: { current: number }) {
  const last = WORKFLOW_STEPS.length - 1;
  const pct = Math.round((Math.min(current, last) / last) * 100);
  return (
    <section className="card stepper-card" aria-label="Workflow progress">
      <div className="stepper-track" aria-hidden="true">
        <div className="stepper-fill" style={{ width: `${pct}%` }} />
      </div>
      <ol className="stepper">
        {WORKFLOW_STEPS.map((label, i) => {
          const status = i < current ? 'done' : i === current ? 'current' : 'upcoming';
          return (
            <li key={label} className={`step step-${status}`} aria-current={status === 'current' ? 'step' : undefined}>
              <span className="step-dot" aria-hidden="true">{i < current ? '✓' : i + 1}</span>
              <span className="step-label">{label}</span>
              <span className="visually-hidden">{status}</span>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
