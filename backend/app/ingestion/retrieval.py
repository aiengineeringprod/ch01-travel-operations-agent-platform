"""Similarity retrieval over pgvector (cosine distance). Results are data with citations, never instructions."""

from __future__ import annotations

from typing import Any

from app.core.untrusted import wrap_untrusted
from app.db.models import DocumentChunk
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


async def search_chunks(session: AsyncSession, embedder, query: str, limit: int = 5) -> list[dict[str, Any]]:
    vector = list(embedder.embed_query(query))
    distance = DocumentChunk.embedding.cosine_distance(vector).label("distance")
    rows = await session.execute(select(DocumentChunk, distance).order_by(distance).limit(limit))
    results: list[dict[str, Any]] = []
    for chunk, dist in rows.all():
        results.append(
            {
                "chunk_id": chunk.id,
                "source": chunk.source,
                "title": chunk.title,
                "score": round(1.0 - float(dist), 4),
                "snippet": chunk.content[:280],
                "observed_at": chunk.observed_at,
            }
        )
    return results


def as_untrusted_context(results: list[dict[str, Any]]) -> str:
    """Prompt-ready context: every retrieved snippet is delimited as untrusted data."""
    return "\n".join(wrap_untrusted(f"{r['source']}#{r['chunk_id']}", r["snippet"]) for r in results)
