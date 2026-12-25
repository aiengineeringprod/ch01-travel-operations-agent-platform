import { describe, expect, it } from 'vitest';
import { render } from '@testing-library/react';
import { StateBadge } from '../src/components/StateBadge';

const STATES = ['proposed', 'approved', 'executing', 'succeeded', 'failed', 'unknown_outcome'] as const;

describe('StateBadge', () => {
  it.each(STATES)('renders %s with a distinct label', (state) => {
    const { getByTestId } = render(<StateBadge state={state} />);
    const el = getByTestId('state-badge');
    expect(el.getAttribute('data-state')).toBe(state);
    expect(el.textContent?.length).toBeGreaterThan(0);
  });

  it('labels unknown_outcome as "Unknown outcome"', () => {
    const { getByTestId } = render(<StateBadge state="unknown_outcome" />);
    expect(getByTestId('state-badge').textContent).toBe('Unknown outcome');
  });

  it('gives all six required states different labels', () => {
    const labels = STATES.map((state) => {
      const { getByTestId, unmount } = render(<StateBadge state={state} />);
      const text = getByTestId('state-badge').textContent;
      unmount();
      return text;
    });
    expect(new Set(labels).size).toBe(STATES.length);
  });
});
