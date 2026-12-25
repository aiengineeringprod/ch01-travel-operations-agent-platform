import excerpts from './code-excerpts.json';

export interface CodeExcerpt {
  id: string;
  title: string;
  file: string;
  explanation: string;
  why: string;
  snippet: string;
}

export const CODE_EXCERPTS: CodeExcerpt[] = excerpts;

export const FOLDER_MAP: Array<{ path: string; purpose: string }> = [
  { path: 'backend/app/agents/', purpose: 'Narrow agents: intent, planner, policy, disruption, rebooking, comms.' },
  { path: 'backend/app/workflows/', purpose: 'LangGraph trip workflow and the approval gate.' },
  { path: 'backend/app/tools/', purpose: 'Tool registry and booking tools with idempotency.' },
  { path: 'backend/app/core/', purpose: 'Pure policy rules and shared domain logic.' },
  { path: 'backend/app/api/', purpose: 'FastAPI routers under /v1 with auth and tenant checks.' },
  { path: 'mcp_server/', purpose: 'FastMCP server exposing booking and search tools.' },
  { path: 'frontend/', purpose: 'This React app, served by nginx, which proxies /api.' },
  { path: 'db/', purpose: 'Schema and migration notes for PostgreSQL with pgvector.' },
  { path: 'deploy/', purpose: 'Docker Compose and deployment notes (not deployed to Azure).' },
];

export const REQUEST_FLOW = [
  'Browser posts a request to /api/v1/trips/plan through nginx.',
  'FastAPI verifies the bearer token and tenant, then calls the orchestrator.',
  'The LangGraph workflow runs intent, retrieval, planner and policy agents in order.',
  'Options that pass policy are shown; the traveler selects one.',
  'Selection creates a proposed operation; approval issues a single-use token.',
  'The booking tool calls the sandbox with an idempotency key; unclear results become UNKNOWN_OUTCOME.',
  'Verification confirms the supplier reference before the ledger and notification steps.',
];
