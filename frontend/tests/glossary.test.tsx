import { describe, expect, it } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { GlossaryPage } from '../src/pages/kb/GlossaryPage';
import { GLOSSARY } from '../src/data/glossary';

describe('glossary', () => {
  it('has at least 30 terms', () => {
    expect(GLOSSARY.length).toBeGreaterThanOrEqual(30);
  });

  it('filters terms by search text', () => {
    render(
      <MemoryRouter>
        <GlossaryPage />
      </MemoryRouter>,
    );
    const input = screen.getByLabelText('Search terms and definitions');
    expect(screen.getAllByText(/./, { selector: 'dt' })).toHaveLength(GLOSSARY.length);

    fireEvent.change(input, { target: { value: 'idempotency' } });
    const terms = screen.getAllByText(/./, { selector: 'dt' }).map((n) => n.textContent);
    expect(terms).toContain('Idempotency key');
    expect(terms.length).toBeLessThan(GLOSSARY.length);

    fireEvent.change(input, { target: { value: 'zzz-no-such-term' } });
    expect(screen.queryAllByText(/./, { selector: 'dt' })).toHaveLength(0);
  });
});
