import math

import pytest
from app.embeddings.hashing import HashingEmbedder
from app.ingestion.pipeline import chunk_documents, load_documents
from app.tools import load_all
from app.tools.registry import ToolDenied, ToolSpec, allowlisted_tools, get_tool, register, tool_catalogue
from pydantic import BaseModel


def test_hashing_embedder_is_deterministic_and_normalised():
    e = HashingEmbedder(64)
    a, b = e.embed_query("Lisbon storm delay"), e.embed_query("Lisbon storm delay")
    assert a == b and len(a) == 64
    assert math.isclose(sum(x * x for x in a), 1.0, rel_tol=1e-9)


def test_hashing_embedder_ranks_related_text_closer():
    e = HashingEmbedder(256)

    def cos(x, y):
        return sum(p * q for p, q in zip(x, y, strict=True))

    q = e.embed_query("cancellation refund terms")
    related = e.embed_query("Refunds always require supervisor approval. Cancellation terms overview.")
    unrelated = e.embed_query("Shinkansen tickets and Tokyo rail stations")
    assert cos(q, related) > cos(q, unrelated)


def test_ingestion_loads_all_fixture_documents_and_chunks_keep_metadata():
    docs = load_documents()
    assert len(docs) >= 4
    chunks = chunk_documents(docs)
    assert chunks and all(c.metadata["source"].endswith(".md") and "chunk_index" in c.metadata for c in chunks)
    assert all(len(c.page_content) <= 700 for c in chunks)


def test_registry_is_allowlisted_and_mutations_require_approval():
    load_all()
    names = {t.name for t in allowlisted_tools()}
    assert {"search_offers", "get_trip_summary", "search_knowledge", "book_offer", "cancel_booking"} <= names
    assert get_tool("book_offer").requires_approval and get_tool("book_offer").side_effect == "mutation"
    assert not get_tool("search_offers").requires_approval
    with pytest.raises(ToolDenied):
        get_tool("drop_database")


def test_registering_a_mutation_without_approval_is_refused():
    class In(BaseModel):
        x: int = 1

    with pytest.raises(RuntimeError):
        register(ToolSpec(name="unsafe_mutation_test", description="d", input_model=In, output_model=In, scopes=frozenset(),
                          side_effect="mutation", timeout_seconds=1, idempotent=False, requires_approval=False))


def test_tool_catalogue_exposes_schemas_and_timeouts():
    load_all()
    catalogue = {t["name"]: t for t in tool_catalogue()}
    assert "properties" in catalogue["book_offer"]["input_schema"]
    assert catalogue["book_offer"]["requires_approval"] is True
    assert all(t["timeout_seconds"] > 0 for t in catalogue.values())
