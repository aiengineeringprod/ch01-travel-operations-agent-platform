const NODES = [
  { x: 10, label: 'Browser' },
  { x: 150, label: 'nginx /api' },
  { x: 290, label: 'FastAPI' },
  { x: 430, label: 'LangGraph orchestrator' },
  { x: 570, label: 'Agents' },
  { x: 710, label: 'Tools / MCP server' },
  { x: 850, label: 'PostgreSQL + pgvector' },
];

/** Static architecture infographic. Flow lines animate unless reduced motion is set. */
export function ArchDiagram() {
  const width = 1000;
  const height = 150;
  return (
    <figure className="arch card">
      <svg
        viewBox={`0 0 ${width} ${height}`}
        role="img"
        aria-labelledby="arch-title arch-desc"
        className="arch-svg"
      >
        <title id="arch-title">Request path through the platform</title>
        <desc id="arch-desc">
          Browser to nginx /api, FastAPI, LangGraph orchestrator, agents, tools and MCP server, then PostgreSQL with pgvector.
        </desc>
        {NODES.slice(0, -1).map((node, i) => (
          <line
            key={`flow-${node.label}`}
            className="arch-flow"
            x1={node.x + 110}
            y1={70}
            x2={NODES[i + 1].x - 4}
            y2={70}
            markerEnd="url(#arrow)"
          />
        ))}
        <defs>
          <marker id="arrow" markerWidth="8" markerHeight="8" refX="6" refY="3" orient="auto">
            <path d="M0,0 L0,6 L7,3 z" fill="#4a6572" />
          </marker>
        </defs>
        {NODES.map((node) => (
          <g key={node.label}>
            <rect x={node.x} y={40} width={110} height={60} rx={10} className="arch-node" />
            <text x={node.x + 55} y={75} textAnchor="middle" className="arch-text">
              {node.label}
            </text>
          </g>
        ))}
        <text x={500} y={135} textAnchor="middle" className="arch-caption">
          Agents never touch suppliers directly: every booking goes through a policy-checked tool.
        </text>
      </svg>
    </figure>
  );
}
