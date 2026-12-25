"""Provider-neutral LLM interface. The deterministic fake is the default and the only one tests use."""

from __future__ import annotations

import hashlib
import re
from typing import Protocol

from app.core.config import Settings
from app.core.untrusted import CLOSE_TAG, OPEN_TAG


class LLMClient(Protocol):
    name: str

    def complete(self, system: str, user: str) -> str: ...


def _strip_untrusted(text: str) -> str:
    """The model never sees untrusted blocks as instructions; they are removed from its summary input."""
    pattern = re.compile(re.escape(OPEN_TAG) + r".*?" + re.escape(CLOSE_TAG), re.DOTALL)
    return pattern.sub("[untrusted block omitted from narrative]", text)


class FakeLLMClient:
    """Deterministic narrative generator: same input always yields the same output."""

    name = "fake-llm"

    def complete(self, system: str, user: str) -> str:
        digest = hashlib.sha256((system + user).encode()).hexdigest()[:8]
        first_line = _strip_untrusted(user).strip().splitlines()[0][:200] if user.strip() else ""
        return f"[{self.name}:{digest}] {first_line}"


class AzureOpenAIChat:
    """Optional adapter. Only constructed when FEATURE_AZURE_OPENAI_CHAT is ON. Tests use a mock transport."""

    name = "azure-openai-chat"

    def __init__(self, settings: Settings, http_client=None):
        from langchain_openai import AzureChatOpenAI

        kwargs = {"http_client": http_client} if http_client is not None else {}
        self._model = AzureChatOpenAI(
            azure_endpoint=settings.azure_openai_endpoint,
            api_key=settings.azure_openai_api_key,
            api_version=settings.azure_openai_api_version,
            azure_deployment=settings.azure_openai_chat_deployment,
            temperature=0,
            max_retries=0,  # a retried completion would double the cost; failures surface to the caller
            **kwargs,
        )

    def complete(self, system: str, user: str) -> str:
        from langchain_core.messages import HumanMessage, SystemMessage

        response = self._model.invoke([SystemMessage(content=system), HumanMessage(content=_strip_untrusted(user))])
        return str(response.content)


def get_llm_client(settings: Settings) -> LLMClient:
    if settings.features.on("AZURE_OPENAI_CHAT"):
        return AzureOpenAIChat(settings)
    return FakeLLMClient()
