import { useState } from 'react';
import { useLocation, useNavigate } from 'react-router';
import { useAuth } from '../api/auth';
import { ApiError } from '../api/client';
import { ProblemBanner } from '../components/ProblemBanner';

export const PERSONAS = [
  { id: 'traveler-a', label: 'Traveler A', role: 'traveler', note: 'Personal tenant; sees own trips; can select and approve own bookings.' },
  { id: 'traveler-b', label: 'Traveler B', role: 'traveler', note: 'Personal tenant; a second traveler for isolation checks.' },
  { id: 'coordinator-acme', label: 'Coordinator (Acme)', role: 'coordinator', note: 'Corporate tenant; reads trips and selects options.' },
  { id: 'supervisor-acme', label: 'Supervisor (Acme)', role: 'supervisor', note: 'Corporate tenant; approves exceptions, ingests events and runs ingestion.' },
] as const;

export function LoginPage() {
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const from = (location.state as { from?: string } | null)?.from ?? '/';
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);

  async function choose(persona: string) {
    setBusy(persona);
    setError(null);
    try {
      await signIn(persona);
      navigate(from, { replace: true });
    } catch (err) {
      setError(err instanceof ApiError ? err : new Error('Sign-in failed'));
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="login card">
      <h1>Sign in</h1>
      <p className="muted">Development personas. Pick one to receive a bearer token for this browser tab.</p>
      <ProblemBanner error={error} />
      <ul className="persona-list">
        {PERSONAS.map((p) => (
          <li key={p.id}>
            <button
              type="button"
              className="persona-button"
              disabled={busy !== null}
              onClick={() => choose(p.id)}
            >
              <span className="persona-name">{p.label}</span>
              <span className="role-tag">{p.role}</span>
              <span className="muted small">{p.note}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
