import { describe, expect, it } from 'vitest';
import { existsSync, readFileSync } from 'node:fs';
import path from 'node:path';
import excerpts from '../src/data/code-excerpts.json';

// Repo root is two levels above frontend/tests.
const REPO_ROOT = path.resolve(__dirname, '../..');

describe('code excerpts', () => {
  it('has at least 8 entries', () => {
    expect(excerpts.length).toBeGreaterThanOrEqual(8);
  });

  for (const ex of excerpts) {
    // NOTE: fails until the lead fills each snippet with text copied verbatim from the real file.
    it(`${ex.id} snippet is a verbatim excerpt of ${ex.file}`, () => {
      const abs = path.resolve(REPO_ROOT, ex.file);
      expect(existsSync(abs), `missing file ${ex.file}`).toBe(true);
      expect(ex.snippet.trim().length, `empty snippet for ${ex.id}`).toBeGreaterThan(0);
      expect(readFileSync(abs, 'utf8')).toContain(ex.snippet);
    });
  }
});
