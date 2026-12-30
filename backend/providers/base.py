"""Provider abstraction types, exceptions, and shared interfaces."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Protocol


class ProviderError(Exception):
    """Base normalized error raised by AI inference providers."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 502,
        reason: str = "provider_error",
        provider: str = "",
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.reason = reason
        self.provider = provider


class ProviderConfigError(ProviderError):
    def __init__(self, message: str, *, provider: str = "") -> None:
        super().__init__(message, status_code=503, reason="not_configured", provider=provider)


class ProviderAuthError(ProviderError):
    def __init__(self, message: str, *, provider: str = "") -> None:
        super().__init__(message, status_code=503, reason="auth_failed", provider=provider)


class ProviderQuotaError(ProviderError):
    def __init__(self, message: str, *, provider: str = "") -> None:
        super().__init__(message, status_code=429, reason="quota_exhausted", provider=provider)


class ProviderTimeoutError(ProviderError):
    def __init__(self, message: str, *, provider: str = "") -> None:
        super().__init__(message, status_code=504, reason="timeout", provider=provider)


class ProviderUnavailableError(ProviderError):
    def __init__(self, message: str, *, provider: str = "") -> None:
        super().__init__(message, status_code=503, reason="unavailable", provider=provider)


@dataclass
class ProviderHealth:
    provider: str
    label: str
    configured: bool
    available: bool
    streaming: bool
    default_model: str
    models: list[str] = field(default_factory=list)
    reason: str = ""
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "label": self.label,
            "configured": self.configured,
            "available": self.available,
            "streaming": self.streaming,
            "default_model": self.default_model,
            "models": self.models,
            "reason": self.reason,
            "error": self.error,
        }


@dataclass
class ChatResult:
    content: str
    provider: str
    model: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    raw_message: dict[str, Any] = field(default_factory=dict)


class AIProvider(Protocol):
    name: str
    label: str
    supports_streaming: bool

    def default_model(self) -> str: ...
    async def list_models(self) -> list[str]: ...
    async def health(self, force: bool = False) -> ProviderHealth: ...
    async def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        model: str | None = None,
        temperature: float = 0.3,
        max_tokens: int = 1400,
        tools: list[dict[str, Any]] | None = None,
    ) -> ChatResult: ...
    def stream_chat(
        self,
        messages: list[dict[str, Any]],
        *,
        model: str | None = None,
        temperature: float = 0.3,
        max_tokens: int = 1400,
    ) -> AsyncIterator[str]: ...
