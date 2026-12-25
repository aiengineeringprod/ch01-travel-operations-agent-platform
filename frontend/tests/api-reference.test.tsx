import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { ApiReferencePage } from '../src/pages/kb/ApiReferencePage';
import { summarizeOpenApi, type OpenApiDoc } from '../src/api/openapi';

const DOC: OpenApiDoc = {
  openapi: '3.1.0',
  info: { title: 'Tiny', version: '0.0.1' },
  paths: {
    '/v1/trips/plan': {
      post: {
        summary: 'Plan a trip',
        requestBody: { content: { 'application/json': { schema: { $ref: '#/components/schemas/PlanRequest' } } } },
        responses: { '201': { description: 'created' }, '422': { description: 'invalid' } },
      },
    },
    '/v1/metrics/summary': {
      get: { summary: 'Metrics', security: [], responses: { '200': { description: 'ok' } } },
    },
  },
  components: {
    schemas: {
      PlanRequest: {
        type: 'object',
        properties: { request_text: { type: 'string' } },
      },
    },
  },
};

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('summarizeOpenApi', () => {
  it('builds method, auth, body and curl for each operation', () => {
    const rows = summarizeOpenApi(DOC);
    expect(rows).toHaveLength(2);
    const plan = rows.find((r) => r.path === '/v1/trips/plan');
    expect(plan?.method).toBe('POST');
    expect(plan?.auth).toBe('Bearer');
    expect(plan?.bodySchema).toBe('PlanRequest');
    expect(plan?.responseCodes).toEqual(['201', '422']);
    expect(plan?.curl).toContain("curl -X POST 'http://localhost:3001/api/v1/trips/plan'");
    expect(plan?.curl).toContain('"request_text": "string"');
    const metrics = rows.find((r) => r.path === '/v1/metrics/summary');
    expect(metrics?.auth).toBe('None');
  });
});

describe('ApiReferencePage', () => {
  it('fetches the OpenAPI document and renders paths with a path filter', async () => {
    const fetchMock = vi.fn(async () => ({
      ok: true,
      status: 200,
      json: async () => DOC,
    }));
    vi.stubGlobal('fetch', fetchMock);

    render(
      <MemoryRouter>
        <ApiReferencePage />
      </MemoryRouter>,
    );

    expect(await screen.findByText('/v1/trips/plan')).toBeTruthy();
    expect(screen.getByText('/v1/metrics/summary')).toBeTruthy();
    expect(fetchMock).toHaveBeenCalledWith('/api/openapi.json', expect.anything());
    expect(screen.getByTitle('Swagger UI').getAttribute('src')).toBe('/api/docs');

    fireEvent.change(screen.getByLabelText('Filter by path'), { target: { value: 'metrics' } });
    expect(screen.queryByText('/v1/trips/plan')).toBeNull();
  });
});
