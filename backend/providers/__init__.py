"""AI provider adapters for CarrierCompass."""

from .base import (
    AIProvider,
    ChatResult,
    ProviderAuthError,
    ProviderConfigError,
    ProviderError,
    ProviderHealth,
    ProviderQuotaError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from .cloudflare_provider import CloudflareProvider
from .ollama_provider import OllamaProvider

__all__ = [
    "AIProvider",
    "ChatResult",
    "CloudflareProvider",
    "OllamaProvider",
    "ProviderAuthError",
    "ProviderConfigError",
    "ProviderError",
    "ProviderHealth",
    "ProviderQuotaError",
    "ProviderTimeoutError",
    "ProviderUnavailableError",
]
