"""Selects the embedder from feature flags. Default (all flags OFF) is the deterministic hashing embedder."""

from __future__ import annotations

from app.core.config import Settings
from app.embeddings.hashing import HashingEmbedder
from langchain_core.embeddings import Embeddings


def uses_azure(settings: Settings) -> bool:
    return settings.features.on("AZURE_OPENAI_EMBEDDINGS")


def get_embedder(settings: Settings) -> Embeddings:
    if uses_azure(settings):
        from app.embeddings.azure_openai import build_azure_embedder

        return build_azure_embedder(settings)
    return HashingEmbedder(settings.embedding_dim)


def embedder_name(settings: Settings) -> str:
    return "azure-openai:text-embedding-3-small" if uses_azure(settings) else f"hashing-{settings.embedding_dim}"
