"""Azure OpenAI embedding adapter (text-embedding-3-small). Used only when FEATURE_AZURE_OPENAI_EMBEDDINGS is ON."""

from __future__ import annotations

from typing import Any

from app.core.config import Settings
from langchain_core.embeddings import Embeddings


def build_azure_embedder(settings: Settings, http_client: Any | None = None) -> Embeddings:
    """Build the adapter. ``http_client`` lets tests pass an httpx client with a mock transport."""
    if not settings.azure_openai_endpoint or not settings.azure_openai_api_key:
        raise RuntimeError("FEATURE_AZURE_OPENAI_EMBEDDINGS requires AZURE_OPENAI_ENDPOINT and AZURE_OPENAI_API_KEY")
    from langchain_openai import AzureOpenAIEmbeddings

    kwargs: dict[str, Any] = {}
    if http_client is not None:
        kwargs["http_client"] = http_client
    return AzureOpenAIEmbeddings(
        azure_endpoint=settings.azure_openai_endpoint,
        api_key=settings.azure_openai_api_key,
        api_version=settings.azure_openai_api_version,
        azure_deployment=settings.azure_openai_embedding_deployment,
        dimensions=settings.embedding_dim,
        **kwargs,
    )
