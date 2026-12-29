"""Server-side provider adapters for chat and embedding inference.

Chat and embedding interfaces are intentionally separate. The initial concrete
adapter uses a trusted, locally operated Ollama endpoint; no provider token is
needed or sent by the browser.
"""

from dataclasses import dataclass
import json
import math
from typing import Protocol

import httpx


class ProviderUnavailable(RuntimeError):
    """A configured inference capability is missing or unavailable."""


class EmbeddingProvider(Protocol):
    def embed_texts(self, texts: list[str]) -> list[list[float]]: ...


class ChatProvider(Protocol):
    def complete(self, messages: list[dict[str, str]]) -> str: ...


@dataclass(frozen=True)
class ProviderToolCall:
    name: str
    arguments: dict


@dataclass(frozen=True)
class ToolChatCompletion:
    content: str
    tool_calls: list[ProviderToolCall]


@dataclass(frozen=True)
class OllamaProvider:
    base_url: str
    model: str
    timeout_seconds: float = 45.0
    transport: httpx.BaseTransport | None = None

    def _post(self, path: str, payload: dict) -> dict:
        try:
            with httpx.Client(
                base_url=self.base_url.rstrip("/"),
                timeout=httpx.Timeout(self.timeout_seconds, connect=2.0),
                transport=self.transport,
                trust_env=False,
            ) as client:
                response = client.post(path, json=payload)
                if len(response.content) > 8_000_000:
                    raise ProviderUnavailable("The inference provider returned an oversized response")
                response.raise_for_status()
                value = response.json()
        except ProviderUnavailable:
            raise
        except (httpx.HTTPError, ValueError) as exc:
            # Do not forward provider bodies, addresses, or model internals to users.
            raise ProviderUnavailable("The configured inference provider is unavailable") from exc
        if not isinstance(value, dict):
            raise ProviderUnavailable("The inference provider returned an invalid response")
        return value

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        if not texts or len(texts) > 101 or any(len(text) > 6000 for text in texts):
            raise ValueError("Embedding batch is outside the supported bounds")
        response = self._post("/api/embed", {"model": self.model, "input": texts, "truncate": True})
        vectors = response.get("embeddings")
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise ProviderUnavailable("The embedding provider returned an invalid vector batch")
        normalized: list[list[float]] = []
        expected_size: int | None = None
        for vector in vectors:
            if not isinstance(vector, list) or not vector or len(vector) > 16384:
                raise ProviderUnavailable("The embedding provider returned an invalid vector")
            if expected_size is None:
                expected_size = len(vector)
            if len(vector) != expected_size:
                raise ProviderUnavailable("The embedding provider returned inconsistent vector sizes")
            try:
                values = [float(item) for item in vector]
            except (TypeError, ValueError) as exc:
                raise ProviderUnavailable("The embedding provider returned non-numeric values") from exc
            if any(not math.isfinite(item) for item in values):
                raise ProviderUnavailable("The embedding provider returned non-finite values")
            normalized.append(values)
        return normalized

    def complete(self, messages: list[dict[str, str]]) -> str:
        response = self._post("/api/chat", {
            "model": self.model,
            "messages": messages,
            "stream": False,
        })
        message = response.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip() or len(content) > 50000:
            raise ProviderUnavailable("The chat provider returned an invalid response")
        return content.strip()

    def complete_with_tools(self, messages: list[dict], tools: list[dict]) -> ToolChatCompletion:
        if not tools or len(tools) > 16:
            raise ValueError("The tool set is outside supported bounds")
        response = self._post("/api/chat", {
            "model": self.model,
            "messages": messages,
            "tools": tools,
            "stream": False,
        })
        message = response.get("message")
        if not isinstance(message, dict):
            raise ProviderUnavailable("The chat provider returned an invalid response")
        content = message.get("content", "")
        if not isinstance(content, str) or len(content) > 50_000:
            raise ProviderUnavailable("The chat provider returned an invalid response")
        raw_calls = message.get("tool_calls", [])
        if not isinstance(raw_calls, list) or len(raw_calls) > 4:
            raise ProviderUnavailable("The chat provider returned an invalid tool request")
        calls: list[ProviderToolCall] = []
        for raw_call in raw_calls:
            function = raw_call.get("function") if isinstance(raw_call, dict) else None
            name = function.get("name") if isinstance(function, dict) else None
            arguments = function.get("arguments") if isinstance(function, dict) else None
            if isinstance(arguments, str):
                try:
                    arguments = json.loads(arguments)
                except ValueError:
                    raise ProviderUnavailable("The chat provider returned invalid tool arguments") from None
            if not isinstance(name, str) or not isinstance(arguments, dict):
                raise ProviderUnavailable("The chat provider returned invalid tool arguments")
            calls.append(ProviderToolCall(name=name, arguments=arguments))
        return ToolChatCompletion(content=content.strip(), tool_calls=calls)


@dataclass(frozen=True)
class OllamaPool:
    """Ordered shared-instance failover pool; never falls back to paid providers."""

    providers: tuple[OllamaProvider, ...]

    def _call(self, method: str, *args):
        last_error: ProviderUnavailable | None = None
        for provider in self.providers:
            try:
                return getattr(provider, method)(*args)
            except ProviderUnavailable as error:
                last_error = error
        raise last_error or ProviderUnavailable("No Ollama instance is configured")

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return self._call("embed_texts", texts)

    def complete(self, messages: list[dict[str, str]]) -> str:
        return self._call("complete", messages)

    def complete_with_tools(self, messages: list[dict], tools: list[dict]) -> ToolChatCompletion:
        return self._call("complete_with_tools", messages, tools)


def _ollama_pool(base_urls: str | tuple[str, ...] | list[str] | None, model: str | None):
    if not base_urls or not model:
        return None
    urls = (base_urls,) if isinstance(base_urls, str) else tuple(base_urls)
    providers = tuple(OllamaProvider(url, model) for url in urls if url)
    if not providers:
        return None
    return providers[0] if len(providers) == 1 else OllamaPool(providers)


def configured_embedding_provider(base_url: str | tuple[str, ...] | list[str] | None, model: str | None) -> EmbeddingProvider | None:
    return _ollama_pool(base_url, model)


def configured_chat_provider(base_url: str | tuple[str, ...] | list[str] | None, model: str | None) -> ChatProvider | None:
    return _ollama_pool(base_url, model)
