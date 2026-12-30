"""Automated tests for CarrierCompass hybrid AI providers, routing, MCP validation, and security."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from providers import (  # noqa: E402
    CloudflareProvider,
    OllamaProvider,
    ProviderAuthError,
    ProviderQuotaError,
)
from security import SlidingWindowRateLimiter, validate_mcp_tool_call  # noqa: E402
from services.ai_router import AIRouter  # noqa: E402
from time_service import deterministic_time_answer  # noqa: E402
import main as backend_main  # noqa: E402


def _cf_mock_transport(handler):
    return httpx.MockTransport(handler)


@pytest.mark.asyncio
async def test_cloudflare_chat_and_streaming(monkeypatch):
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "acct_test")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "tok_test")
    monkeypatch.setenv("CLOUDFLARE_MODEL", "@cf/meta/llama-3.1-8b-instruct-fast")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/ai/models/search"):
            return httpx.Response(200, json={"success": True, "result": []})
        body = json.loads(request.content.decode("utf-8"))
        if body.get("stream"):
            sse = (
                'data: {"response":"Hello "}\n\n'
                'data: {"response":"world!"}\n\n'
                'data: [DONE]\n\n'
            )
            return httpx.Response(200, content=sse.encode("utf-8"), headers={"content-type": "text/event-stream"})
        return httpx.Response(200, json={"success": True, "result": {"response": "Cloud reply ok"}})

    provider = CloudflareProvider(transport=_cf_mock_transport(handler))
    health = await provider.health(force=True)
    assert health.available is True
    assert health.configured is True

    res = await provider.chat([{"role": "user", "content": "Hi"}])
    assert res.content == "Cloud reply ok"
    assert res.provider == "cloudflare"

    tokens = []
    async for tok in provider.stream_chat([{"role": "user", "content": "Hi"}]):
        tokens.append(tok)
    assert "".join(tokens) == "Hello world!"


@pytest.mark.asyncio
async def test_cloudflare_quota_and_auth_errors(monkeypatch):
    monkeypatch.setenv("CLOUDFLARE_ACCOUNT_ID", "acct_test")
    monkeypatch.setenv("CLOUDFLARE_API_TOKEN", "tok_test")

    quota_provider = CloudflareProvider(
        transport=_cf_mock_transport(
            lambda req: httpx.Response(429, json={"success": False, "errors": [{"message": "Daily neuron quota reached"}]})
        )
    )
    with pytest.raises(ProviderQuotaError):
        await quota_provider.chat([{"role": "user", "content": "Hi"}])

    auth_provider = CloudflareProvider(
        transport=_cf_mock_transport(
            lambda req: httpx.Response(401, json={"success": False, "errors": [{"message": "Invalid token"}]})
        )
    )
    with pytest.raises(ProviderAuthError):
        await auth_provider.chat([{"role": "user", "content": "Hi"}])


@pytest.mark.asyncio
async def test_ollama_discovery_8b_cap_and_chat(monkeypatch):
    monkeypatch.setenv("ENABLE_LOCAL_OLLAMA", "true")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/api/tags"):
            return httpx.Response(
                200,
                json={
                    "models": [
                        {"name": "gemma4:26b", "size": 18_000_000_000, "details": {"parameter_size": "25.2B"}},
                        {"name": "qwen3:8b", "size": 5_200_000_000, "details": {"parameter_size": "8.2B"}},
                        {"name": "llama3.2:3b", "size": 2_000_000_000, "details": {"parameter_size": "3.2B"}},
                    ]
                },
            )
        if request.url.path.endswith("/api/chat"):
            body = json.loads(request.content.decode("utf-8"))
            if body.get("stream"):
                ndjson = '{"message":{"content":"Local "},"done":false}\n{"message":{"content":"stream"},"done":true}\n'
                return httpx.Response(200, content=ndjson.encode("utf-8"))
            return httpx.Response(200, json={"message": {"content": "Local qwen3 reply"}})
        return httpx.Response(404)

    ollama = OllamaProvider(transport=_cf_mock_transport(handler))
    health = await ollama.health()
    assert health.available is True
    assert "qwen3:8b" in health.models
    assert "gemma4:26b" not in health.models

    reply = await ollama.chat([{"role": "user", "content": "Test"}])
    assert reply.content == "Local qwen3 reply"
    assert reply.model == "qwen3:8b"

    streamed = []
    async for tok in ollama.stream_chat([{"role": "user", "content": "Test"}]):
        streamed.append(tok)
    assert "".join(streamed) == "Local stream"


@pytest.mark.asyncio
async def test_router_explicit_selection_and_no_silent_deception(monkeypatch):
    monkeypatch.delenv("CLOUDFLARE_ACCOUNT_ID", raising=False)
    monkeypatch.delenv("CLOUDFLARE_API_TOKEN", raising=False)
    monkeypatch.setenv("AI_DEFAULT_PROVIDER", "cloudflare")

    cf = CloudflareProvider(transport=_cf_mock_transport(lambda req: httpx.Response(401)))
    ol = OllamaProvider(
        transport=_cf_mock_transport(
            lambda req: httpx.Response(
                200,
                json={"models": [{"name": "qwen3:8b", "size": 5_000_000_000, "details": {"parameter_size": "8B"}}]},
            )
        )
    )
    router = AIRouter(cloudflare=cf, ollama=ol)

    # Auto mode selects healthy Ollama when Cloudflare is unconfigured, with transparent reason
    chosen, fb, reason = await router.select_provider("auto")
    assert chosen == "ollama"
    assert fb is False
    assert "Cloud AI" in reason

    # Explicit request for Cloudflare without allow_fallback must NOT silently switch to Ollama
    chosen_explicit, fb_explicit, err = await router.select_provider("cloudflare", allow_fallback=False)
    assert chosen_explicit == "cloudflare"
    assert fb_explicit is False
    assert "not configured" in err.lower()


def test_mcp_tool_validation_and_ssrf_blocking():
    allowed = {"browser_navigate", "youtube_search_videos", "youtube_get_transcript"}

    with pytest.raises(ValueError):
        validate_mcp_tool_call("browser_run_code_unsafe", {}, allowed)

    with pytest.raises(ValueError):
        validate_mcp_tool_call("browser_navigate", {"url": "http://127.0.0.1:11434/api/tags"}, allowed)

    with pytest.raises(ValueError):
        validate_mcp_tool_call("browser_navigate", {"url": "file:///etc/passwd"}, allowed)

    with pytest.raises(ValueError):
        validate_mcp_tool_call("youtube_get_transcript", {"video_id": "../bad"}, allowed)

    ok = validate_mcp_tool_call("browser_navigate", {"url": "https://example.com"}, allowed)
    assert ok["url"] == "https://example.com"


def test_rate_limiter_and_deterministic_time():
    limiter = SlidingWindowRateLimiter(limit_per_minute=2)
    limiter.check("client-1")
    limiter.check("client-1")
    with pytest.raises(Exception) as exc_info:
        limiter.check("client-1")
    assert getattr(exc_info.value, "status_code", None) == 429

    assert deterministic_time_answer("What is the current date and time?") is not None


def test_conversation_isolation_between_clients(tmp_path, monkeypatch):
    monkeypatch.setattr(backend_main, "DB_PATH", tmp_path / "test_chat.db")
    backend_main.init_db()

    with TestClient(backend_main.app) as client:
        r1 = client.post("/api/conversations", json={"title": "User A Thread"}, headers={"X-Client-Id": "visitor-aaa111"})
        assert r1.status_code == 200
        cid_a = r1.json()["id"]

        r_list_a = client.get("/api/conversations", headers={"X-Client-Id": "visitor-aaa111"})
        assert len(r_list_a.json()["conversations"]) == 1

        r_list_b = client.get("/api/conversations", headers={"X-Client-Id": "visitor-bbb222"})
        assert r_list_b.json()["conversations"] == []

        r_get_b = client.get(f"/api/conversations/{cid_a}/messages", headers={"X-Client-Id": "visitor-bbb222"})
        assert r_get_b.status_code == 404

        r_time = client.post(
            "/api/ai/chat",
            json={"message": "What time is it right now?", "stream": False},
            headers={"X-Client-Id": "visitor-aaa111"},
        )
        assert r_time.status_code == 200
        assert r_time.json()["provider"] == "system_clock"
