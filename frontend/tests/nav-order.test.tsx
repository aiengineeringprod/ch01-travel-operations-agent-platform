import { describe, expect, it } from 'vitest';
import { render, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { Sidebar } from '../src/components/Layout';

describe('left navigation order', () => {
  it('renders domain items first, then Knowledge Base items in the required order', () => {
    const { getByRole } = render(
      <MemoryRouter>
        <Sidebar />
      </MemoryRouter>,
    );
    const nav = getByRole('navigation', { name: 'Main navigation' });
    const domain = within(nav).getAllByRole('list')[0];
    const kb = within(nav).getAllByRole('list')[1];
    const domainLabels = within(domain).getAllByRole('link').map((a) => a.textContent);
    const kbLabels = within(kb).getAllByRole('link').map((a) => a.textContent);

    expect(domainLabels).toEqual([
      'Dashboard',
      'Trip Requests',
      'Approvals',
      'Operations',
      'Disruptions',
      'Audit',
      'Ingestion',
    ]);
    expect(kbLabels).toEqual([
      'Term glossary',
      'About this Project',
      'Tools & Frameworks',
      'Explain the Code',
      'API Reference',
      'Check My Understanding',
    ]);
  });

  it('has Check My Understanding as the last link in the menu', () => {
    const { getAllByRole } = render(
      <MemoryRouter>
        <Sidebar />
      </MemoryRouter>,
    );
    const links = getAllByRole('link');
    expect(links[links.length - 1].textContent).toBe('Check My Understanding');
    expect(links[links.length - 1].getAttribute('href')).toBe('/kb/quiz');
  });

  it('exposes a labelled navigation landmark', () => {
    const { getByRole } = render(
      <MemoryRouter>
        <Sidebar />
      </MemoryRouter>,
    );
    expect(getByRole('navigation', { name: 'Main navigation' })).toBeTruthy();
  });
});
