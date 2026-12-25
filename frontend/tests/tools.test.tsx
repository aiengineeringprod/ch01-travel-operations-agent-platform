import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { ToolsPage } from '../src/pages/kb/ToolsPage';
import { TOOLS } from '../src/data/tools';

const pkg = JSON.parse(readFileSync(path.resolve(__dirname, '..', 'package.json'), 'utf8')) as {
  dependencies: Record<string, string>;
  devDependencies: Record<string, string>;
};
const pinned = { ...pkg.dependencies, ...pkg.devDependencies };

describe('tools table', () => {
  it('lists a version for every tool row', () => {
    for (const row of TOOLS) {
      expect(row.version.trim().length, row.name).toBeGreaterThan(0);
    }
  });

  it('frontend versions match the exact versions pinned in package.json', () => {
    const frontendRows = TOOLS.filter((t) => t.npmPackage);
    expect(frontendRows.length).toBeGreaterThanOrEqual(6);
    for (const row of frontendRows) {
      const name = row.npmPackage as string;
      expect(pinned[name], `${name} must be pinned in package.json`).toBeDefined();
      expect(pinned[name], name).not.toMatch(/^[\^~]/);
      expect(row.version, name).toBe(pinned[name]);
    }
  });

  it('renders every row with its version', () => {
    render(
      <MemoryRouter>
        <ToolsPage />
      </MemoryRouter>,
    );
    for (const row of TOOLS) {
      expect(screen.getByText(row.name)).toBeTruthy();
    }
    expect(screen.getByText('0.168.4')).toBeTruthy();
    expect(screen.getByText('19.3.1')).toBeTruthy();
  });
});
