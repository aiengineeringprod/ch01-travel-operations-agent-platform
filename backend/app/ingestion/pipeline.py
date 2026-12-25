"""Document ingestion pipeline: load -> chunk -> embed -> store in pgvector.

Idempotent: a chunk is identified by a content hash, so re-running the pipeline over
unchanged documents inserts nothing. Every chunk keeps its source, title, observation time
and ingestion time so retrieval can cite and date its evidence.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import FIXTURES_DIR, Settings
from app.db.models import DocumentChunk, IngestionRun
from app.embeddings.factory import embedder_name
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

DOCS_DIR = FIXTURES_DIR / "docs"
DOCUMENT_OBSERVED_AT = datetime(2026, 12, 24, 0, 0, tzinfo=UTC)


def load_documents(directory: Path = DOCS_DIR) -> list[Document]:
    documents: list[Document] = []
    for path in sorted(directory.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        first = text.splitlines()[0] if text.strip() else path.stem
        title = first.lstrip("# ").strip() or path.stem
        documents.append(
            Document(page_content=text, metadata={"source": path.name, "title": title, "observed_at": DOCUMENT_OBSERVED_AT.isoformat()})
        )
    return documents


def chunk_documents(documents: list[Document]) -> list[Document]:
    splitter = RecursiveCharacterTextSplitter(chunk_size=600, chunk_overlap=60, separators=["\n## ", "\n\n", "\n", ". ", " "])
    chunks: list[Document] = []
    for doc in documents:
        for index, piece in enumerate(splitter.split_text(doc.page_content)):
            chunks.append(Document(page_content=piece, metadata={**doc.metadata, "chunk_index": index}))
    return chunks


def content_hash(source: str, chunk_index: int, content: str) -> str:
    return hashlib.sha256(f"{source}|{chunk_index}|{content}".encode()).hexdigest()


async def run_ingestion(session: AsyncSession, settings: Settings, embedder) -> IngestionRun:
    run = IngestionRun(status="running", embedder=embedder_name(settings), documents=0, chunks=0)
    session.add(run)
    await session.flush()

    documents = load_documents()
    chunks = chunk_documents(documents)
    vectors = embedder.embed_documents([c.page_content for c in chunks]) if chunks else []

    inserted = 0
    for chunk, vector in zip(chunks, vectors, strict=True):
        source = chunk.metadata["source"]
        index = chunk.metadata["chunk_index"]
        digest = content_hash(source, index, chunk.page_content)
        exists = await session.scalar(select(DocumentChunk.id).where(DocumentChunk.content_hash == digest))
        if exists is not None:
            continue
        session.add(
            DocumentChunk(
                run_id=run.id,
                source=source,
                title=chunk.metadata["title"][:200],
                chunk_index=index,
                content=chunk.page_content,
                content_hash=digest,
                embedding=list(vector),
                observed_at=datetime.fromisoformat(chunk.metadata["observed_at"]),
            )
        )
        inserted += 1
    run.documents = len(documents)
    run.chunks = inserted
    run.status = "succeeded"
    run.finished_at = datetime.now(UTC)
    await session.commit()
    return run
