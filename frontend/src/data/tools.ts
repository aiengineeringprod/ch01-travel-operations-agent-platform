export interface ToolRow {
  name: string;
  version: string;
  role: string;
  why: string;
  /** When set, the version must equal this package's pinned version in package.json. */
  npmPackage?: string;
}

export const TOOLS: ToolRow[] = [
  { name: 'FastAPI', version: '0.168.4', role: 'HTTP API (backend)', why: 'Typed request and response models with generated OpenAPI docs.' },
  { name: 'Pydantic', version: '2.14.4', role: 'Data validation (backend)', why: 'Validates the typed trip brief and every API payload at the boundary.' },
  { name: 'SQLAlchemy', version: '2.1.10', role: 'ORM and queries (backend)', why: 'Explicit queries that can carry tenant filters on every statement.' },
  { name: 'Alembic', version: '1.20.1', role: 'Schema migrations', why: 'Versioned database changes that can be reviewed and rolled back.' },
  { name: 'PostgreSQL 16 (pgvector/pgvector:pg16 image)', version: '16', role: 'Ledger, audit and vector store', why: 'One transactional database for state, audit and embeddings.' },
  { name: 'pgvector', version: '0.5.1', role: 'Vector similarity search', why: 'Keeps embeddings next to the data they describe.' },
  { name: 'LangChain core', version: '1.9.6', role: 'Model and document abstractions', why: 'Shared interfaces for embeddings and retrievers.' },
  { name: 'LangChain text splitters', version: '1.2.0', role: 'Chunking documents', why: 'Splits sources into citable chunks with stable boundaries.' },
  { name: 'LangGraph', version: '1.3.6', role: 'Agent orchestration graph', why: 'Explicit states and transitions, so the approval gate is a visible node.' },
  { name: 'langgraph-checkpoint-postgres', version: '3.3.0', role: 'Durable graph checkpoints', why: 'Workflows survive restarts while waiting for a human approval.' },
  { name: 'MCP Python SDK (FastMCP)', version: '1.30.0', role: 'Tool server', why: 'Exposes booking tools to agents through a standard protocol.' },
  { name: 'PyJWT', version: '2.15.1', role: 'Token verification', why: 'Verifies bearer tokens and expiry on each request.' },
  { name: 'OpenTelemetry SDK', version: '1.46.2', role: 'Tracing', why: 'Connects a request to its agent and tool spans.' },
  { name: 'OpenTelemetry OTLP/HTTP exporter', version: '1.46.2', role: 'Span export (FEATURE_OTEL_EXPORTER)', why: 'Sends the spans to a collector when the flag is on; tests use an in-memory exporter.' },
  { name: 'Redis', version: '8.2.1 client, 7.4 server', role: 'Shared rate limit (FEATURE_SHARED_RATE_LIMIT)', why: 'One counter per caller across replicas; off by default, behind a Compose profile.' },
  { name: 'httpx', version: '0.29.0', role: 'HTTP client and mock transports', why: 'Fetches the JWKS and exercises the Azure adapters and load test without live calls.' },
  { name: 'cryptography', version: '51.0.1', role: 'RSA keys in tests', why: 'Generates local keys to test RS256 validation against a mocked JWKS.' },
  { name: 'prometheus-client', version: '0.27.0', role: 'Metrics endpoint', why: 'Exposes counters such as policy denials and unknown outcomes.' },
  { name: 'uvicorn', version: '0.58.0', role: 'ASGI server', why: 'Runs the FastAPI app inside the container.' },
  { name: 'psycopg', version: '3.3.11', role: 'PostgreSQL driver', why: 'Modern driver used by SQLAlchemy and the checkpointer.' },
  { name: 'pytest', version: '9.2.0', role: 'Backend tests', why: 'Runs unit and golden-dataset tests.' },
  { name: 'pytest-asyncio', version: '1.5.0', role: 'Async backend tests', why: 'Lets tests await agent and tool calls.' },
  { name: 'Playwright (Python)', version: 'version not pinned in this repo', role: 'Screenshot capture', why: 'Captures UI screenshots for the documentation.' },
  { name: 'Docker Compose', version: 'Compose v2 file format', role: 'Local multi-container run', why: 'Starts nginx, API and PostgreSQL together.' },
  { name: 'nginx', version: '1.27', role: 'Frontend server and /api proxy', why: 'Serves the static app and forwards /api to FastAPI.' },
  { name: 'Azure Container Apps', version: 'managed service (no version)', role: 'Target hosting (not deployed)', why: 'Runs the containers without managing a cluster.' },
  { name: 'Azure Database for PostgreSQL Flexible Server', version: 'managed service (no version)', role: 'Target database (not deployed)', why: 'Managed PostgreSQL with pgvector support.' },
  { name: 'Azure OpenAI (text-embedding-3-small)', version: 'text-embedding-3-small', role: 'Embedding model (FEATURE_AZURE_OPENAI_EMBEDDINGS, off by default)', why: 'Compact embeddings for retrieval; the hashing embedder is the default.' },
  { name: 'Azure Key Vault (Bicep)', version: 'managed service (no version)', role: 'Secrets referenced by managed identity (not deployed)', why: 'Keeps the database URL, JWT secret and OpenAI key out of the template.' },
  { name: 'ruff', version: '0.17.8', role: 'Python lint (backend, MCP, scripts)', why: 'One fast linter over the Python code; run in CI.' },
  { name: 'pip-audit', version: '2.10.1', role: 'Dependency vulnerability audit', why: 'Checks the backend lock file against known advisories.' },
  { name: 'React', version: '19.3.1', role: 'Frontend UI', why: 'Component model for the dashboard and workflow views.', npmPackage: 'react' },
  { name: 'Vite', version: '8.4.6', role: 'Frontend build and dev server', why: 'Fast dev server and production bundles.', npmPackage: 'vite' },
  { name: 'TypeScript', version: '7.1.2', role: 'Static types', why: 'Catches contract mismatches with the API.', npmPackage: 'typescript' },
  { name: 'React Router', version: '7.18.8', role: 'Client-side routing', why: 'Nested layouts for the sidebar and protected routes.', npmPackage: 'react-router' },
  { name: 'Recharts', version: '3.11.3', role: 'Charts', why: 'Declarative bar chart of operations by state.', npmPackage: 'recharts' },
  { name: 'Vitest', version: '5.1.2', role: 'Frontend tests', why: 'Vite-native test runner with jsdom.', npmPackage: 'vitest' },
  { name: 'Testing Library (React)', version: '16.3.3', role: 'Component tests', why: 'Tests what the user sees and can click.', npmPackage: '@testing-library/react' },
];
