"""Local Ollama inference provider preserving 8B VRAM optimizations."""

from __future__ import annotations

import json
import os
from typing import Any, AsyncIterator

import httpx

try:
    from ..ollama_models import ranked_ollama_models
except ImportError:
    from ollama_models import ranked_ollama_models

from .base import (
    ChatResult,
    ProviderConfigError,
    ProviderError,
    ProviderHealth,
    ProviderTimeoutError,
    ProviderUnavailableError,
)


def _env_flag(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


class OllamaProvider:
    name = "ollama"
    label = "Local AI (Ollama)"
    supports_streaming = True

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport

    def is_enabled(self) -> bool:
        return _env_flag("ENABLE_LOCAL_OLLAMA", True)

    def base_url(self) -> str:
        return os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").strip().rstrip("/")

    def default_model(self) -> str:
        return os.getenv("OLLAMA_DEFAULT_MODEL", "").strip() or os.getenv("OLLAMA_AGENT_MODEL", "qwen3:8b").strip()

    def _client(self, timeout: httpx.Timeout) -> httpx.AsyncClient:
        kwargs: dict[str, Any] = {"timeout": timeout}
        if self._transport is not None:
            kwargs["transport"] = self._transport
        return httpx.AsyncClient(**kwargs)

    async def list_models(self, requested: str | None = None) -> list[str]:
        if not self.is_enabled():
            return []
        async with self._client(httpx.Timeout(4.0, connect=1.5)) as client:
            return await ranked_ollama_models(client, self.base_url(), requested or self.default_model())

    async def health(self, force: bool = False) -> ProviderHealth:
        if not self.is_enabled():
            return ProviderHealth(
                provider=self.name,
                label=self.label,
                configured=False,
                available=False,
                streaming=True,
                default_model=self.default_model(),
                models=[],
                reason="disabled",
                error="Local Ollama is disabled in this cloud environment.",
            )
        try:
            async with self._client(httpx.Timeout(2.5, connect=1.0)) as client:
                models = await ranked_ollama_models(client, self.base_url(), self.default_model())
            if not models:
                return ProviderHealth(
                    provider=self.name,
                    label=self.label,
                    configured=True,
                    available=False,
                    streaming=True,
                    default_model=self.default_model(),
                    models=[],
                    reason="no_models",
                    error="Ollama is offline or no eligible local models (<=8B) are installed.",
                )
            return ProviderHealth(
                provider=self.name,
                label=self.label,
                configured=True,
                available=True,
                streaming=True,
                default_model=models[0],
                models=models,
            )
        except httpx.TimeoutException:
            return ProviderHealth(
                provider=self.name,
                label=self.label,
                configured=True,
                available=False,
                streaming=True,
                default_model=self.default_model(),
                models=[],
                reason="timeout",
                error="Local Ollama health check timed out.",
            )
        except Exception:
            return ProviderHealth(
                provider=self.name,
                label=self.label,
                configured=True,
                available=False,
                streaming=True,
                default_model=self.default_model(),
                models=[],
                reason="unavailable",
                error="Local Ollama is offline.",
            )

    async def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        model: str | None = None,
        temperature: float = 0.3,
        max_tokens: int = 1400,
        tools: list[dict[str, Any]] | None = None,
        num_ctx: int = 4096,
        keep_alive: str | int = "10m",
    ) -> ChatResult:
        if not self.is_enabled():
            raise ProviderConfigError("Local Ollama is disabled in this environment.", provider=self.name)

        candidates = await self.list_models(model)
        if not candidates:
            raise ProviderUnavailableError(
                "Local Ollama is offline or no eligible local model is ready.",
                provider=self.name,
            )

        ordered = [model] + [m for m in candidates if m != model] if (model and model in candidates) else candidates
        last_exc: Exception | None = None
        async with self._client(httpx.Timeout(300.0, connect=10.0)) as client:
            for candidate in ordered:
                try:
                    response = await client.post(
                        f"{self.base_url()}/api/chat",
                        json={
                            "model": candidate,
                            "messages": messages,
                            "stream": False,
                            "think": False,
                            "keep_alive": keep_alive,
                            "options": {"num_ctx": num_ctx, "temperature": temperature},
                            "tools": tools or [],
                        },
                    )
                    response.raise_for_status()
                    assistant = response.json().get("message", {})
                    return ChatResult(
                        content=str(assistant.get("content") or "").strip(),
                        provider=self.name,
                        model=candidate,
                        tool_calls=assistant.get("tool_calls") or [],
                        raw_message=assistant,
                    )
                except (httpx.TimeoutException, httpx.HTTPStatusError, httpx.ConnectError) as exc:
                    last_exc = exc
                    continue
        if isinstance(last_exc, httpx.TimeoutException):
            raise ProviderTimeoutError("Local Ollama timed out while generating a response.", provider=self.name) from last_exc
        raise ProviderUnavailableError("Local Ollama could not complete the request.", provider=self.name) from last_exc

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        *,
        model: str | None = None,
        temperature: float = 0.3,
        max_tokens: int = 1400,
        num_ctx: int = 4096,
        keep_alive: str | int = "10m",
    ) -> AsyncIterator[str]:
        if not self.is_enabled():
            raise ProviderConfigError("Local Ollama is disabled in this environment.", provider=self.name)

        candidates = await self.list_models(model)
        if not candidates:
            raise ProviderUnavailableError(
                "Local Ollama is offline or no eligible local model is ready.",
                provider=self.name,
            )

        ordered = [model] + [m for m in candidates if m != model] if (model and model in candidates) else candidates
        last_error: ProviderError | None = None
        async with self._client(httpx.Timeout(connect=5.0, read=None, write=10.0, pool=5.0)) as client:
            for candidate in ordered:
                emitted = False
                try:
                    async with client.stream(
                        "POST",
                        f"{self.base_url()}/api/chat",
                        json={
                            "model": candidate,
                            "messages": messages,
                            "stream": True,
                            "think": False,
                            "keep_alive": keep_alive,
                            "options": {"num_ctx": num_ctx, "temperature": temperature},
                        },
                    ) as response:
                        if response.status_code != 200:
                            await response.aread()
                            continue
                        async for raw_line in response.aiter_lines():
                            if not raw_line:
                                continue
                            try:
                                data = json.loads(raw_line)
                            except json.JSONDecodeError:
                                continue
                            if data.get("error"):
                                last_error = ProviderUnavailableError(
                                    "Local Ollama returned a generation error.",
                                    provider=self.name,
                                )
                                break
                            token = str(data.get("message", {}).get("content") or "")
                            if token:
                                emitted = True
                                yield token
                            if data.get("done"):
                                return
                        if emitted:
                            return
                except httpx.TimeoutException as exc:
                    last_error = ProviderTimeoutError("Local Ollama timed out while streaming.", provider=self.name)
                    if emitted:
                        raise last_error from exc
                except httpx.HTTPError as exc:
                    last_error = ProviderUnavailableError("Could not reach Local Ollama.", provider=self.name)
                    if emitted:
                        raise last_error from exc
        if last_error:
            raise last_error
        raise ProviderUnavailableError("Local Ollama could not stream a response.", provider=self.name)
