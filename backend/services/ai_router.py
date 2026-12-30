"""Intelligent routing across Cloud AI (Cloudflare) and Local AI (Ollama)."""

from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from typing import Any, AsyncIterator

try:
    from ..providers import (
        CloudflareProvider,
        OllamaProvider,
        ProviderError,
        ProviderHealth,
        ProviderUnavailableError,
    )
except ImportError:
    from providers import (
        CloudflareProvider,
        OllamaProvider,
        ProviderError,
        ProviderHealth,
        ProviderUnavailableError,
    )


@dataclass
class RoutedStream:
    provider: str
    model: str
    fallback_used: bool
    fallback_reason: str
    chunks: AsyncIterator[str]


class AIRouter:
    """Explicitly route inference requests between Cloudflare Workers AI and Local Ollama."""

    def __init__(
        self,
        cloudflare: CloudflareProvider | None = None,
        ollama: OllamaProvider | None = None,
    ) -> None:
        self.cloudflare = cloudflare or CloudflareProvider()
        self.ollama = ollama or OllamaProvider()

    def configured_default(self) -> str:
        raw = os.getenv("AI_DEFAULT_PROVIDER", "cloudflare").strip().lower()
        return raw if raw in {"cloudflare", "ollama", "auto"} else "cloudflare"

    async def status(self, force: bool = False) -> dict[str, Any]:
        cf_health, ol_health = await asyncio.gather(
            self.cloudflare.health(force=force),
            self.ollama.health(force=force),
        )
        preferred = self.configured_default()
        if preferred == "ollama":
            active = "ollama" if ol_health.available else ("cloudflare" if cf_health.available else "ollama")
        elif preferred == "cloudflare":
            active = "cloudflare" if cf_health.available else ("ollama" if ol_health.available else "cloudflare")
        else:
            active = "cloudflare" if cf_health.available else ("ollama" if ol_health.available else "cloudflare")

        return {
            "default_provider": preferred,
            "active_provider": active,
            "providers": {
                "cloudflare": cf_health.to_dict(),
                "ollama": ol_health.to_dict(),
            },
        }

    def _get_adapter(self, name: str):
        if name == "cloudflare":
            return self.cloudflare
        if name == "ollama":
            return self.ollama
        raise ProviderUnavailableError(f"Unsupported AI provider '{name}'.")

    async def select_provider(
        self,
        requested_provider: str | None = None,
        *,
        allow_fallback: bool = False,
    ) -> tuple[str, bool, str]:
        """Return (provider_name, fallback_used, fallback_reason) without silent deception."""
        req = (requested_provider or "auto").strip().lower()
        if req in {"cloudflare", "ollama"}:
            adapter = self._get_adapter(req)
            health = await adapter.health()
            if health.available:
                return req, False, ""
            if allow_fallback:
                other_name = "ollama" if req == "cloudflare" else "cloudflare"
                other_health = await self._get_adapter(other_name).health()
                if other_health.available:
                    return (
                        other_name,
                        True,
                        health.error or f"{req} was unavailable; switched to {other_name}.",
                    )
            return req, False, health.error

        # Automatic selection uses AI_DEFAULT_PROVIDER first, then healthy alternative.
        cf_health, ol_health = await asyncio.gather(
            self.cloudflare.health(),
            self.ollama.health(),
        )
        preferred = self.configured_default()
        if preferred == "ollama":
            if ol_health.available:
                return "ollama", False, ""
            if cf_health.available:
                return "cloudflare", True, ol_health.error or "Local Ollama is offline; using Cloud AI."
            raise ProviderUnavailableError(
                ol_health.error or "Local Ollama is offline and Cloud AI is not configured."
            )

        if cf_health.available:
            return "cloudflare", False, ""
        if ol_health.available:
            reason = (
                cf_health.error
                if cf_health.configured
                else "Cloud AI is not configured on this server; using Local Ollama."
            )
            return "ollama", bool(cf_health.configured), reason
        raise ProviderUnavailableError(
            cf_health.error or ol_health.error or "No AI provider is currently available."
        )

    async def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        provider: str | None = None,
        model: str | None = None,
        allow_fallback: bool = False,
        temperature: float = 0.3,
        max_tokens: int = 1400,
        tools: list[dict[str, Any]] | None = None,
        num_ctx: int = 4096,
    ):
        chosen, fallback_used, fallback_reason = await self.select_provider(
            provider, allow_fallback=allow_fallback
        )
        adapter = self._get_adapter(chosen)
        try:
            if chosen == "ollama":
                result = await adapter.chat(
                    messages,
                    model=model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    tools=tools,
                    num_ctx=num_ctx,
                )
            else:
                result = await adapter.chat(
                    messages,
                    model=model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
            return result, fallback_used, fallback_reason
        except ProviderError as exc:
            if not allow_fallback:
                raise
            other = "ollama" if chosen == "cloudflare" else "cloudflare"
            other_health = await self._get_adapter(other).health()
            if not other_health.available:
                raise
            other_adapter = self._get_adapter(other)
            if other == "ollama":
                result = await other_adapter.chat(
                    messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    tools=tools,
                    num_ctx=num_ctx,
                )
            else:
                result = await other_adapter.chat(
                    messages,
                    temperature=temperature,
                    max_tokens=max_tokens,
                )
            return result, True, f"{exc.message} Switched to {other}."

    async def stream_chat(
        self,
        messages: list[dict[str, Any]],
        *,
        provider: str | None = None,
        model: str | None = None,
        allow_fallback: bool = False,
        temperature: float = 0.3,
        max_tokens: int = 1400,
        num_ctx: int = 4096,
    ) -> RoutedStream:
        chosen, fallback_used, fallback_reason = await self.select_provider(
            provider, allow_fallback=allow_fallback
        )
        adapter = self._get_adapter(chosen)
        models = await adapter.list_models()
        chosen_model = (model if (model and model in models) else None) or (models[0] if models else adapter.default_model())
        if chosen == "ollama":
            iterator = adapter.stream_chat(
                messages,
                model=chosen_model,
                temperature=temperature,
                max_tokens=max_tokens,
                num_ctx=num_ctx,
            )
        else:
            iterator = adapter.stream_chat(
                messages,
                model=chosen_model,
                temperature=temperature,
                max_tokens=max_tokens,
            )
        return RoutedStream(
            provider=chosen,
            model=chosen_model,
            fallback_used=fallback_used,
            fallback_reason=fallback_reason,
            chunks=iterator,
        )


ai_router = AIRouter()
