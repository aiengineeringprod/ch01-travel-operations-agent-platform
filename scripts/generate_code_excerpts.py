"""Generates the Explain the Code data from real source files.

Every snippet is copied verbatim from the repository file: the script finds the anchor line,
takes the configured number of lines, and fails loudly if the anchor is missing or ambiguous.
The frontend test re-reads each file and checks the snippet is still present verbatim.

Run: python3 scripts/generate_code_excerpts.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "frontend" / "src" / "data" / "code-excerpts.json"

EXCERPTS = [
    {"id": "intent-agent", "title": "Intent agent: typed trip brief", "file": "backend/app/agents/intent_agent.py",
     "anchor": "    def run(self, request_text: str) -> TripBrief:", "lines": 30,
     "explanation": "Turns free text into a typed TripBrief and records missing mandatory constraints as explicit unknowns.",
     "why": "Downstream agents work on typed fields, so a missing date becomes an unknown rather than an invented value."},
    {"id": "planner-agent", "title": "Planner agent: candidates from the catalogue only", "file": "backend/app/agents/planner_agent.py",
     "anchor": "    def run(self, brief: TripBrief, offers: list[dict], now: datetime)", "lines": 26,
     "explanation": "Builds candidate options from stored supplier snapshots, filters by budget and accessibility, and grades confidence by age.",
     "why": "The planner cannot invent availability; every option keeps its citation, observation time and uncertainty."},
    {"id": "policy-agent", "title": "Policy agent: versioned rules", "file": "backend/app/agents/policy_agent.py",
     "anchor": "    def run(self, candidates: list[CandidateOption], rule: dict | None", "lines": 26,
     "explanation": "Applies price limits and refundability rules from a named policy version and returns violation, review or compliant.",
     "why": "Compliance is decided by deterministic rules that cite a rule version, so audits can reproduce the decision."},
    {"id": "disruption-agent", "title": "Disruption monitor: impact analysis", "file": "backend/app/agents/disruption_agent.py",
     "anchor": "    def run(self, segments: list[dict], event: dict) -> Impact:", "lines": 20,
     "explanation": "Matches a supplier or weather event to trip segments by supplier reference or location.",
     "why": "Impact is computed from structured fields; the event summary is stored and shown as data only."},
    {"id": "rebooking-agent", "title": "Rebooking agent: proposals only", "file": "backend/app/agents/rebooking_agent.py",
     "anchor": "    def run(self, impact: Impact, segments: list[dict]", "lines": 17,
     "explanation": "Proposes alternatives of the same kind in the same place, excluding the affected supplier reference.",
     "why": "The agent never books. Each proposal becomes a PROPOSED operation that waits for a human approval."},
    {"id": "comms-agent", "title": "Communications agent: no false success", "file": "backend/app/agents/comms_agent.py",
     "anchor": "    def draft(self, *, state: str, label: str, reference: str | None) -> str:", "lines": 9,
     "explanation": "Drafts the traveller message from the stored operation state. A success message needs a supplier reference.",
     "why": "Customers are never told a change succeeded before the tool confirmed it."},
    {"id": "trip-graph", "title": "LangGraph orchestrator: the state graph", "file": "backend/app/workflows/trip_graph.py",
     "anchor": "def build_graph(checkpointer):", "lines": 22,
     "explanation": "Wires intake, retrieval, planning, policy, two interrupts (selection and approval), execution and notification.",
     "why": "Explicit edges make the workflow testable. Interrupts persist in PostgreSQL, so a paused trip survives restarts."},
    {"id": "approval-service", "title": "Approval service: single-use tokens", "file": "backend/app/services/approvals.py",
     "anchor": "async def consume_token(session: AsyncSession", "lines": 9,
     "explanation": "Looks up the token by its hash, checks binding to the operation, then consumes it with a conditional UPDATE.",
     "why": "The conditional UPDATE makes consumption atomic, so two concurrent executions cannot both succeed."},
    {"id": "execution", "title": "Approval-gated execution", "file": "backend/app/services/operations.py",
     "anchor": "        reference = await asyncio.wait_for(", "lines": 24,
     "explanation": "Calls the sandbox adapter under a timeout. A timeout records UNKNOWN_OUTCOME; a rejection records FAILED.",
     "why": "An unknown outcome is never retried blindly. Reconciliation against the supplier ledger resolves it."},
    {"id": "registry", "title": "Tool registry: allowlist and enforcement", "file": "backend/app/tools/registry.py",
     "anchor": "async def invoke(", "lines": 40,
     "explanation": "Validates input, checks scopes, requires an approval for mutations, applies the timeout and audits every call.",
     "why": "Authorization lives in code, not in prompts. A model cannot call a tool that is not registered here."},
    {"id": "booking-tools", "title": "Booking tool group", "file": "backend/app/tools/booking_tools.py",
     "anchor": "async def _book(ctx: RunContext", "lines": 10,
     "explanation": "The book_offer tool forwards the approval reference to the execution service, which re-verifies it.",
     "why": "Tool handlers stay thin; the binding rules are tested once in the approval service."},
    {"id": "policy-engine", "title": "Policy engine: operation approvals", "file": "backend/app/core/policy.py",
     "anchor": "    def _operation_approve(self, p: Principal", "lines": 14,
     "explanation": "Decides who may approve: travellers for their own requests, supervisors for others, supervisors only for refunds.",
     "why": "Separation of duties is a rule with a name, so every decision cites the rule it used in the audit log."},
    {"id": "auth", "title": "Authentication: JWT validation", "file": "backend/app/core/auth.py",
     "anchor": "def decode_token(token: str, settings: Settings, jwks: JWKSCache | None = None) -> Principal:", "lines": 30,
     "explanation": "Validates signature, issuer, audience and expiry. RS256 keys come from the JWKS only when FEATURE_OIDC_JWKS is on; the demo issuer is refused outside development.",
     "why": "Identity comes only from verified claims; production never accepts the demo issuer."},
    {"id": "ingestion", "title": "Ingestion pipeline: load, chunk, embed, store", "file": "backend/app/ingestion/pipeline.py",
     "anchor": "async def run_ingestion(session: AsyncSession", "lines": 26,
     "explanation": "Loads Markdown documents, splits them, embeds the chunks and inserts them into pgvector with a content hash.",
     "why": "Content hashes make re-runs idempotent, and each chunk keeps its source and observation time for citations."},
    {"id": "sandbox", "title": "Sandbox supplier adapter", "file": "backend/app/tools/sandbox_adapters.py",
     "anchor": "    async def book(", "lines": 30,
     "explanation": "Records the supplier-side booking by idempotency key. SOLDOUT refs reject; TIMEOUT refs record and then lose the response.",
     "why": "The timeout case models a real failure: the supplier booked, but the platform did not hear back."},
    {"id": "mcp-server", "title": "MCP server: FastMCP definition", "file": "mcp_server/server.py",
     "anchor": "    mcp = FastMCP(", "lines": 14,
     "explanation": "Creates the streamable HTTP MCP server with instructions that state the approval rule for mutations.",
     "why": "MCP clients learn the safety rules from the server itself, and the server enforces them again."},
    {"id": "mcp-mutation", "title": "MCP mutation tool", "file": "mcp_server/tools_booking.py",
     "anchor": "    async def book_offer(", "lines": 8,
     "explanation": "Exposes book_offer with a required approval token and an optional tokenized payment reference.",
     "why": "The token is part of the tool schema, so MCP clients cannot call the tool without it."},
]


def excerpt_for(entry: dict) -> str:
    path = ROOT / entry["file"]
    lines = path.read_text(encoding="utf-8").splitlines()
    hits = [i for i, line in enumerate(lines) if line.startswith(entry["anchor"]) or entry["anchor"] in line]
    if len(hits) != 1:
        raise SystemExit(f"anchor for {entry['id']} matched {len(hits)} times in {entry['file']}")
    start = hits[0]
    return "\n".join(lines[start:start + entry["lines"]]).rstrip()


def main() -> None:
    out = []
    for entry in EXCERPTS:
        out.append({k: entry[k] for k in ("id", "title", "file", "explanation", "why")} | {"snippet": excerpt_for(entry)})
    OUT.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {len(out)} excerpts to {OUT}")


if __name__ == "__main__":
    main()
