import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { ApprovalsPage } from '../src/pages/ApprovalsPage';
import type { FeatureReport } from '../src/api/features';

const calls: Array<{ method: string; path: string; body?: unknown }> = [];
let features: FeatureReport;

const PROPOSED = {
  id: '11111111-2222-4333-8444-555555555555',
  trip_id: 'trip-1',
  type: 'refund',
  option_id: null,
  state: 'proposed',
  amount_minor: 18000,
  currency: 'EUR',
  idempotency_key: 'refund:x',
  supplier_confirmation: null,
  approval: null,
  failure_reason: null,
  created_at: '2026-12-25T10:00:00Z',
  updated_at: '2026-12-25T10:00:00Z',
};

vi.mock('../src/api/auth', () => ({ useAuth: () => ({ role: 'supervisor' }) }));
vi.mock('../src/api/client', async () => {
  const actual = await vi.importActual<typeof import('../src/api/client')>('../src/api/client');
  return {
    ...actual,
    apiRequest: vi.fn(async (path: string, options: { method?: string; body?: unknown } = {}) => {
      const method = options.method ?? 'GET';
      calls.push({ method, path, body: options.body });
      if (path === '/v1/platform/features') return features;
      if (path.startsWith('/v1/approvals')) return { items: [], total: 0, limit: 50, offset: 0 };
      if (path.startsWith('/v1/operations?')) return { items: [PROPOSED], total: 1, limit: 50, offset: 0 };
      if (path.endsWith('/approve')) return { operation: PROPOSED, approval_token: 'tok_single_use_value_0123456789', approval_expires_at: '2026-12-25T10:15:00Z' };
      if (path.endsWith('/execute')) return { ...PROPOSED, state: 'succeeded' };
      throw new Error(`unexpected ${path}`);
    }),
  };
});

function flags(on: string[]): FeatureReport {
  return {
    app_env: 'test',
    flags: [{ name: 'ONE_CLICK_EXECUTE', env: 'FEATURE_ONE_CLICK_EXECUTE', enabled: on.includes('ONE_CLICK_EXECUTE'), default: false, summary: '', requires: [], unverified_when_enabled: '' }],
    enabled: on,
  };
}

beforeEach(() => {
  calls.length = 0;
});

describe('approve and execute are separate steps by default (FEATURE_ONE_CLICK_EXECUTE OFF)', () => {
  it('approve issues a token but does not execute until the separate execute step', async () => {
    features = flags([]);
    render(<ApprovalsPage />);
    fireEvent.click(await screen.findByRole('button', { name: 'Approve' }));
    expect((await screen.findByTestId('approval-token')).textContent).toBe('tok_single_use_value_0123456789');
    expect(calls.some((c) => c.path.endsWith('/execute'))).toBe(false);
    expect(screen.getByTestId('approval-mode').textContent).toContain('FEATURE_ONE_CLICK_EXECUTE is OFF');

    fireEvent.click(screen.getByRole('button', { name: 'Execute with this token' }));
    await waitFor(() => expect(calls.some((c) => c.path.endsWith('/execute'))).toBe(true));
    const execute = calls.find((c) => c.path.endsWith('/execute'));
    expect(execute?.body).toEqual({ approval_token: 'tok_single_use_value_0123456789' });
    expect(await screen.findByText('Operation executed with the approval token.')).toBeTruthy();
  });

  it('shows the separate-step explanation and the execute button only after approval', async () => {
    features = flags([]);
    render(<ApprovalsPage />);
    expect(await screen.findByRole('button', { name: 'Approve' })).toBeTruthy();
    expect(screen.queryByRole('button', { name: 'Execute with this token' })).toBeNull();
  });
});

describe('one-click execution when FEATURE_ONE_CLICK_EXECUTE is ON', () => {
  it('approve also executes in the same click', async () => {
    features = flags(['ONE_CLICK_EXECUTE']);
    render(<ApprovalsPage />);
    await waitFor(() => expect(screen.getByTestId('approval-mode').textContent).toContain('one-click'));
    fireEvent.click(await screen.findByRole('button', { name: 'Approve' }));
    await waitFor(() => expect(calls.some((c) => c.path.endsWith('/execute'))).toBe(true));
        expect(screen.queryByRole('button', { name: 'Execute with this token' })).toBeNull();
  });
});
