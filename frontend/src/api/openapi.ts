/* Minimal typing and summarisation of an OpenAPI 3 document for the API reference page. */

export interface OpenApiDoc {
  openapi?: string;
  info?: { title?: string; version?: string };
  paths: Record<string, Record<string, OpenApiOperation | unknown>>;
  components?: { schemas?: Record<string, unknown>; securitySchemes?: Record<string, unknown> };
}

interface OpenApiParam {
  name: string;
  in: string;
  required?: boolean;
  schema?: unknown;
}

export interface OpenApiOperation {
  summary?: string;
  operationId?: string;
  security?: Array<Record<string, string[]>>;
  parameters?: OpenApiParam[];
  requestBody?: { content?: Record<string, { schema?: unknown }> };
  responses?: Record<string, unknown>;
}

export const HTTP_METHODS = ['get', 'post', 'put', 'patch', 'delete'] as const;

export interface EndpointRow {
  method: string;
  path: string;
  summary: string;
  auth: 'Bearer' | 'None';
  params: string[];
  bodySchema: string | null;
  bodyExample: string | null;
  responseCodes: string[];
  curl: string;
}

const BASE_URL = 'http://localhost:3001/api';

function schemaName(schema: unknown): string | null {
  if (!schema || typeof schema !== 'object') return null;
  const ref = (schema as { $ref?: string }).$ref;
  if (ref) return ref.split('/').pop() ?? ref;
  return null;
}

/** Builds a placeholder JSON value from a schema, following local $refs a few levels deep. */
export function exampleFromSchema(schema: unknown, doc: OpenApiDoc, depth = 0): unknown {
  if (!schema || typeof schema !== 'object' || depth > 4) return null;
  const s = schema as Record<string, unknown>;
  if (typeof s.$ref === 'string') {
    const name = s.$ref.split('/').pop() ?? '';
    return exampleFromSchema(doc.components?.schemas?.[name], doc, depth + 1);
  }
  if (Array.isArray(s.enum) && s.enum.length > 0) return s.enum[0];
  switch (s.type) {
    case 'object': {
      const props = (s.properties ?? {}) as Record<string, unknown>;
      const out: Record<string, unknown> = {};
      for (const [key, value] of Object.entries(props)) {
        out[key] = exampleFromSchema(value, doc, depth + 1);
      }
      return out;
    }
    case 'array':
      return [exampleFromSchema(s.items, doc, depth + 1)];
    case 'integer':
    case 'number':
      return 0;
    case 'boolean':
      return true;
    default:
      return 'string';
  }
}

export function summarizeOpenApi(doc: OpenApiDoc): EndpointRow[] {
  const rows: EndpointRow[] = [];
  for (const [path, item] of Object.entries(doc.paths ?? {})) {
    for (const method of HTTP_METHODS) {
      const op = (item as Record<string, unknown>)[method] as OpenApiOperation | undefined;
      if (!op) continue;
      const auth: 'Bearer' | 'None' = Array.isArray(op.security) && op.security.length === 0 ? 'None' : 'Bearer';
      const bodySchema = op.requestBody?.content
        ? schemaName(Object.values(op.requestBody.content)[0]?.schema) ?? 'inline'
        : null;
      const bodyExample = op.requestBody?.content
        ? JSON.stringify(exampleFromSchema(Object.values(op.requestBody.content)[0]?.schema, doc), null, 2)
        : null;
      const params = (op.parameters ?? []).map((p) => `${p.name} (${p.in}${p.required ? ', required' : ''})`);
      const upper = method.toUpperCase();
      const url = `${BASE_URL}${path.replace(/\{([^}]+)\}/g, (_m, name: string) => `{${name}}`)}`;
      const parts = [`curl -X ${upper} '${url}'`];
      if (auth === 'Bearer') parts.push(`-H 'Authorization: Bearer <token>'`);
      if (bodyExample) {
        parts.push(`-H 'Content-Type: application/json'`);
        parts.push(`-d '${bodyExample.replace(/\s+/g, ' ')}'`);
      }
      rows.push({
        method: upper,
        path,
        summary: op.summary ?? op.operationId ?? '',
        auth,
        params,
        bodySchema,
        bodyExample,
        responseCodes: Object.keys(op.responses ?? {}),
        curl: parts.join(' \\\n  '),
      });
    }
  }
  return rows;
}
