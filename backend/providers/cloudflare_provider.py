"""Cloudflare Workers AI REST & SSE provider adapter."""

from __future__ import annotations

import json
import os
import time
from typing import Any, AsyncIterator

import httpx

from .base import (
    ChatResult,
    ProviderAuthError,
    ProviderConfigError,
    ProviderError,
    ProviderHealth,
    ProviderQuotaError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)

DEFAULT_CLOUDFLARE_MODEL = "@cf/meta/llama-3.1-8b-instruct-fast"
CLOUDFLARE_FREE_MODELS = (
    "@cf/meta/llama-3.1-8b-instruct-fast",
    "@cf/meta/llama-3.2-3b-instruct",
    "@cf/qwen/qwen2.5-7b-instruct-awq",
    "@cf/google/gemma-3-12b-it",
    "@cf/mistralai/mistral-7b-instruct-v0.2",
)


def _extract_cloudflare_error(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return ""
    errors = payload.get("errors")
    if isinstance(errors, list) and errors:
        msg = str(errors[0].get("message") or "").strip()
        if msg:
            return msg
    return str(payload.get("message") or "").strip()


def _raise_for_status(response: httpx.Response) -> None:
    if response.is_success:
        return
    status = response.status_code
    detail = _extract_cloudflare_error(response).lower()
    if status in {401, 403}:
        raise ProviderAuthError(
            "Cloud AI authentication failed. Check server Cloudflare credentials.",
            provider="cloudflare",
        )
    if status == 429 or any(word in detail for word in ("quota", "limit", "neuron", "rate")):
        raise ProviderQuotaError(
            "Cloud AI free-tier quota or rate limit has been reached. Please try again later or switch to Local Ollama.",
            provider="cloudflare",
        )
    if status in {408, 504}:
        raise ProviderTimeoutError("Cloud AI timed out while generating a response.", provider="cloudflare")
    raise ProviderUnavailableError(
        "Cloud AI is temporarily unavailable. Please try again shortly.",
        provider="cloudflare",
    )


def _extract_text(payload: dict[str, Any]) -> str:
    result = payload.get("result") if isinstance(payload.get("result"), dict) else payload
    if isinstance(result.get("response"), str):
        return result["response"]
    choices = result.get("choices")
    if isinstance(choices, list) and choices:
        message = choices[0].get("message") or {}
        if isinstance(message.get("content"), str):
            return message["content"]
    return ""


def _extract_stream_token(chunk: dict[str, Any]) -> str:
    if isinstance(chunk.get("response"), str):
        return chunk["response"]
    choices = chunk.get("choices")
    if isinstance(choices, list) and choices:
        delta = choices[0].get("delta") or {}
        if isinstance(delta.get("content"), str):
            return delta["content"]
    return ""


class CloudflareProvider:
    name = "cloudflare"
    label = "Cloud AI (Cloudflare Workers AI)"
    supports_streaming = True

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport
        self._cached_health: tuple[float, ProviderHealth] | None = None

    def _account_id(self) -> str:
        return os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()

    def _api_token(self) -> str:
        return os.getenv("CLOUDFLARE_API_TOKEN", "").strip()

    def default_model(self) -> str:
        return os.getenv("CLOUDFLARE_MODEL", "").strip() or DEFAULT_CLOUDFLARE_MODEL

    def _timeout(self) -> httpx.Timeout:
        raw = os.getenv("CLOUDFLARE_TIMEOUT_SECONDS", "45").strip()
        try:
            read_timeout = max(5.0, min(float(raw), 180.0))
        except ValueError:
            read_timeout = 45.0
        return httpx.Timeout(read_timeout, connect=8.0)

    def is_configured(self) -> bool:
        return bool(self._account_id() and self._api_token())

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_token()}",
            "Content-Type": "application/json",
        }

    def _client(self, timeout: httpx.Timeout | None = None) -> httpx.AsyncClient:
        kwargs: dict[str, Any] = {"timeout": timeout or self._timeout()}
        if self._transport is not None:
            kwargs["transport"] = self._transport
        return httpx.AsyncClient(**kwargs)

    async def list_models(self) -> list[str]:
        configured = self.default_model()
        models = [configured]
        for candidate in CLOUDFLARE_FREE_MODELS:
            if candidate not in models:
                models.append(candidate)
        return models

    async def health(self, force: bool = False) -> ProviderHealth:
        models = await self.list_models()
        default_model = self.default_model()
        if not self.is_configured():
            return ProviderHealth(
                provider=self.name,
                label=self.label,
                configured=False,
                available=False,
                streaming=True,
                default_model=default_model,
                models=models,
                reason="not_configured",
                error="Cloud AI credentials are not configured on this server.",
            )

        now = time.monotonic()
        if not force and self._cached_health and (now - self._cached_health[0]) < 30.0:
            return self._cached_health[1]

        url = f"https://api.cloudflare.com/client/v4/accounts/{self._account_id()}/ai/models/search"
        health = ProviderHealth(
            provider=self.name,
            label=self.label,
            configured=True,
            available=False,
            streaming=True,
            default_model=default_model,
            models=models,
        )
        try:
            async with self._client(httpx.Timeout(6.0, connect=4.0)) as client:
                response = await client.get(
                    url,
                    params={"per_page": 1},
                    headers={"Authorization": f"Bearer {self._api_token()}"},
                )
            if response.is_success:
                data = response.json()
                if data.get("success", True):
                    health.available = True
                else:
                    health.reason = "auth_failed"
                    health.error = "Cloud AI token verification failed."
            elif response.status_code in {401, 403}:
                health.reason = "auth_failed"
                health.error = "Cloud AI authentication failed."
            elif response.status_code == 429:
                health.reason = "quota_exhausted"
                health.error = "Cloud AI free-tier quota reached."
            else:
                health.reason = "unavailable"
                health.error = f"Cloud AI returned HTTP {response.status_code}."
        except httpx.TimeoutException:
            health.reason = "timeout"
            health.error = "Cloud AI health check timed out."
        except (httpx.HTTPError, ValueError):
            health.reason = "unavailable"
            health.error = "Could not reach Cloudflare Workers AI."

        self._cached_health = (now, health)
        return health

    def _run_url(self, model: str) -> str:
        safe_model = model.lstrip("/")
        return f"https://api.cloudflare.com/client/v4/accounts/{self._account_id()}/ai/run/{safe_model}"

    def _sanitize_messages(self, messages: list[dict[str, Any]]) -> list[dict[str, str]]:
        sanitized: list[dict[str, str]] = []
        for entry in messages:
            role = entry.get("role")
            if role not in {"system", "user", "assistant"}:
                continue
            content = str(entry.get("content") or "").strip()
            if content:
                sanitized.append({"role": role, "content": content})
        return sanitized

    async def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        model: str | None = None,
        temperature: float = 0.3,
        max_tokens: int = 1400,
        tools: list[dict[str, Any]] | None = None,
    ) -> ChatResult:
        if not self.is_configured():
            raise ProviderConfigError("Cloud AI credentials are not configured on this server.", provider=self.name)

        target_model = (model or "").strip() or self.default_model()
        payload = {
            "messages": self._sanitize_messages(messages),
            "stream": False,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        try:
            async with self._client() as client:
                response = await client.post(
                    self._run_url(target_model),
                    headers=self._headers(),
                    json=payload,
                )
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError("Cloud AI timed out while generating a response.", provider=self.name) from exc
        except httpx.HTTPError as exc:
            raise ProviderUnavailableError("Could not connect to Cloud AI.", provider=self.name) from exc

        _raise_for_status(response)
        try:
            data = response.json()
        except ValueError as exc:
            raise ProviderError("Cloud AI returned an unexpected response format.", provider=self.name) from exc

        if data.get("success") is False:
            raise ProviderUnavailableError("Cloud AI could not complete the request.", provider=self.name)
        text = _extract_text(data).strip()
        if not text:
            raise ProviderUnavailableError("Cloud AI returned an empty response.", provider=self.name)
        return ChatResult(
            content=text,
            provider=self.name,
            model=target_model,
            raw_message={"role": "assistant", "content": text},
        )

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        *,
        model: str | None = None,
        temperature: float = 0.3,
        max_tokens: int = 1400,
    ) -> AsyncIterator[str]:
        if not self.is_configured():
            raise ProviderConfigError("Cloud AI credentials are not configured on this server.", provider=self.name)

        target_model = (model or "").strip() or self.default_model()
        payload = {
            "messages": self._sanitize_messages(messages),
            "stream": True,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        try:
            async with self._client() as client:
                async with client.stream(
                    "POST",
                    self._run_url(target_model),
                    headers=self._headers(),
                    json=payload,
                ) as response:
                    if not response.is_success:
                        await response.aread()
                        _raise_for_status(response)
                    async for raw_line in response.aiter_lines():
                        line = raw_line.strip()
                        if not line:
                            continue
                        if line.startswith("data:"):
                            line = line[5:].strip()
                        if not line or line == "[DONE]":
                            continue
                        try:
                            chunk = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        if isinstance(chunk, dict) and chunk.get("error"):
                            raise ProviderUnavailableError("Cloud AI interrupted the stream.", provider=self.name)
                        token = _extract_stream_token(chunk) if isinstance(chunk, dict) else ""
                        if token:
                            yield token
        except ProviderError:
            raise
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError("Cloud AI timed out while streaming.", provider=self.name) from exc
        except httpx.HTTPError as exc:
            raise ProviderUnavailableError("Could not connect to Cloud AI.", provider=self.name) from exc
