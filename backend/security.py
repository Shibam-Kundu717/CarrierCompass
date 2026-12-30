"""Security helpers: CORS policy, rate limiting, input/tool validation, and client scoping."""

from __future__ import annotations

import ipaddress
import os
import re
import time
from collections import defaultdict, deque
from typing import Any
from urllib.parse import urlsplit

from fastapi import HTTPException, Request

SAFE_CLIENT_ID_RE = re.compile(r"^[a-zA-Z0-9_.-]{3,64}$")
YOUTUBE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
MAX_MESSAGE_CHARS = 8000
MAX_SYSTEM_PROMPT_CHARS = 4000
MAX_HISTORY_ITEMS = 20


def parse_cors_origins() -> list[str]:
    raw = os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,https://carriercompass-iota.vercel.app,https://shibam-kundu717.github.io",
    )
    origins = [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]
    return origins or ["http://localhost:5173", "http://127.0.0.1:5173"]


def resolve_client_id(request: Request, explicit_user_id: str | None = None) -> str:
    """Resolve an isolated client ID from X-Client-Id header or explicit user_id."""
    header_id = (request.headers.get("x-client-id") or "").strip()
    if header_id and SAFE_CLIENT_ID_RE.match(header_id):
        return header_id
    if explicit_user_id and SAFE_CLIENT_ID_RE.match(explicit_user_id.strip()):
        return explicit_user_id.strip()
    return "demo-student"


class SlidingWindowRateLimiter:
    """In-memory per-IP/client sliding-window rate limiter for AI endpoints."""

    def __init__(self, limit_per_minute: int | None = None) -> None:
        self._override = limit_per_minute
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def limit(self) -> int:
        if self._override is not None:
            return max(1, self._override)
        raw = os.getenv("AI_RATE_LIMIT_PER_MINUTE", "30").strip()
        try:
            return max(1, min(int(raw), 600))
        except ValueError:
            return 30

    def check(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - 60.0
        bucket = self._hits[key]
        while bucket and bucket[0] < cutoff:
            bucket.popleft()
        cap = self.limit()
        if len(bucket) >= cap:
            raise HTTPException(
                status_code=429,
                detail="Too many AI requests. Please wait a minute and try again.",
            )
        bucket.append(now)


ai_rate_limiter = SlidingWindowRateLimiter()


def client_rate_key(request: Request) -> str:
    forwarded = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    host = forwarded or (request.client.host if request.client else "local")
    cid = (request.headers.get("x-client-id") or "").strip()[:64]
    return f"{host}:{cid}"


def is_safe_public_url(url: str) -> bool:
    """Block file://, javascript:, localhost, and private/link-local SSRF targets."""
    try:
        parsed = urlsplit(url.strip())
    except ValueError:
        return False
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False
    host = parsed.hostname.strip().lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
        return False
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
            return False
    except ValueError:
        pass
    return True


def validate_mcp_tool_call(name: str, arguments: dict[str, Any], allowed_tools: set[str]) -> dict[str, Any]:
    """Validate model-generated MCP arguments before executing any tool."""
    if not isinstance(name, str) or name not in allowed_tools:
        raise ValueError("Requested tool is not allowed.")
    if not isinstance(arguments, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    cleaned: dict[str, Any] = {}
    for key, value in arguments.items():
        if isinstance(value, str) and len(value) > 2000:
            raise ValueError(f"Tool argument '{key}' exceeds maximum length.")
        cleaned[key] = value
    if name == "browser_navigate":
        url = str(cleaned.get("url") or "").strip()
        if not is_safe_public_url(url):
            raise ValueError("Blocked navigation to non-public or invalid URL.")
        cleaned["url"] = url
    elif name == "youtube_get_transcript":
        vid = str(cleaned.get("video_id") or "").strip()
        if not YOUTUBE_ID_RE.fullmatch(vid):
            raise ValueError("Invalid YouTube video ID.")
        cleaned["video_id"] = vid
    elif name == "youtube_search_videos":
        query = str(cleaned.get("query") or "").strip()
        if not query or len(query) > 200:
            raise ValueError("Invalid YouTube search query.")
        cleaned["query"] = query
    return cleaned
