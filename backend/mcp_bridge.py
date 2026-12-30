"""Local Ollama agent backed by Playwright and YouTube MCP servers."""

from __future__ import annotations

import asyncio
from datetime import date, datetime
from email.utils import parsedate_to_datetime
import html
import json
import logging
import os
import re
import sys
from contextlib import AsyncExitStack
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus, urlsplit
import xml.etree.ElementTree as ET

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

try:
    from .time_service import add_clock_context, deterministic_time_answer
    from .ollama_models import ranked_ollama_models
    from .providers import ProviderError
    from .security import validate_mcp_tool_call
    from .services.ai_router import ai_router
except ImportError:
    from time_service import add_clock_context, deterministic_time_answer
    from ollama_models import ranked_ollama_models
    from providers import ProviderError
    from security import validate_mcp_tool_call
    from services.ai_router import ai_router

OLLAMA_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
logger = logging.getLogger("carriercompass.agent")
MAX_AGENT_STEPS = 8
COLLABORATION_QUERY_RE = re.compile(
    r"\b(review|audit|critique|debug|compare|evaluate|assess|verify|check|"
    r"pros and cons|trade[ -]?offs|architecture|complex|thoroughly|multiple agents|"
    r"multiple models|independent review)\b",
    re.IGNORECASE,
)
CURRENT_DATA_RE = re.compile(
    r"\b(current(?:ly)?|latest|today|right now|as of now|live|up[ -]to[ -]date|"
    r"recent(?:ly)?|newest|breaking|this week|this month|current events|what(?:'s| is) happening)\b",
    re.IGNORECASE,
)
MARKET_PRICE_RE = re.compile(
    r"\b(gold|silver|platinum|palladium|bitcoin|btc|stock|share|currency)\b.{0,45}"
    r"\b(price|rate|value|cost|quote)\b|"
    r"\b(price|rate|value|cost|quote)\b.{0,45}"
    r"\b(gold|silver|platinum|palladium|bitcoin|btc|stock|share|currency)\b",
    re.IGNORECASE,
)
SEARCH_PROMISE_RE = re.compile(
    r"\b(?:i(?:'| wi)?ll|i(?:'| a)m going to|let me)\b.{0,80}"
    r"\b(?:search(?:ing)?|look(?:ing)?\s+up)\b|"
    r"\bsearching (?:the web|now)\b",
    re.IGNORECASE,
)
RESEARCH_QUERY_RE = re.compile(
    r"\b(best|top|recommend(?:ed|ation)?|compare|comparison|versus|vs\.?|"
    r"pros and cons|review|worth (?:buying|getting)|which .{0,80}\b(?:buy|choose|use|pick)\b)",
    re.IGNORECASE,
)
NEWS_QUERY_RE = re.compile(
    r"\b(news|headlines?|breaking|latest developments|recent developments|news updates|"
    r"current events|what(?:'s| is) happening|new developments|"
    r"dating|relationship status|married)\b",
    re.IGNORECASE,
)
TOOL_INTENT_RE = re.compile(
    r"https?://|\b(youtube|transcript|video|browse|browser|navigate|click|website|"
    r"webpage|scrape|open\s+(?:the\s+)?(?:page|site|url|link)|search\s+(?:online|the\s+web))\b",
    re.IGNORECASE,
)
DEFAULT_OLLAMA_MODEL = os.getenv("OLLAMA_AGENT_MODEL", "qwen2.5:7b")
BROWSER_TOOLS = {
    "browser_navigate",
    "browser_snapshot",
    "browser_click",
    "browser_type",
    "browser_press_key",
    "browser_navigate_back",
    "browser_wait_for",
    "browser_find",
}
SYSTEM_PROMPT = (
    "You are a helpful local assistant. Use browser tools to navigate and inspect "
    "web pages when asked, and YouTube tools to search videos or retrieve transcripts. "
    "Only use available tools when they help answer the user's request. Summarize "
    "tool results clearly and never claim an action succeeded if its tool failed. "
    "When search results or fetched pages are supplied, use their actual facts to "
    "answer the user's question in this response. Give the result first, then a short "
    "explanation and relevant dates or qualifications. Cite the source with a Markdown "
    "link when a URL is available. Never respond only with a search plan, narration, "
    "or a promise to provide the answer later. If the evidence does not contain the "
    "answer, say specifically what could not be verified and what evidence is missing. "
    "For best-product or recommendation questions, give a clear leading choice and "
    "several alternatives matched to different uses, with short evidence-based tradeoffs. "
    "Do not invent prices, benchmark results, or specifications absent from the sources. "
    "For latest-news questions, prioritize the newest dated reports, summarize what "
    "happened, give each source link and its publication date when the article shows it, "
    "and say when dates or recent coverage cannot be verified. Do not call a search-feed "
    "index date the article's publication date. "
    "You control an isolated Playwright browser, not the user's personal Chrome tabs. "
    "For current or time-sensitive facts, prices, rates, news, and weather, always "
    "search the live web; never answer from model memory. Use the captured live-search "
    "evidence first, and use browser tools when direct retrieval is unavailable. "
    "When using a browser, start with a Bing search results page, inspect it with "
    "browser_snapshot, and follow a result link that is actually present on that page. "
    "Do not invent or guess direct article URLs. If a page returns an error or has no "
    "usable result, make another browser tool call to try Google or DuckDuckGo. "
    "Do not merely tell the user you will search; perform the alternate search before "
    "answering, and never claim you verified a value without seeing it on a page. "
    "Inspect the page for its publication or update time and relevant region, currency, "
    "unit, or purity. If those details are missing or no current source can be verified, "
    "ask a concise clarification or state that you could not verify the current value."
)


class MCPManager:
    """Own two long-lived stdio MCP sessions and expose their Ollama tools."""

    def __init__(self) -> None:
        self._stack: AsyncExitStack | None = None
        self.sessions: dict[str, ClientSession] = {}
        self.tools: list[dict[str, Any]] = []
        self._tool_sessions: dict[str, tuple[ClientSession, str]] = {}
        self.startup_errors: dict[str, str] = {}
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        async with self._lock:
            if self._stack is not None:
                return
            enable_subprocesses = os.getenv(
                "ENABLE_MCP_SUBPROCESS",
                "false" if os.getenv("VERCEL") else "true",
            ).strip().lower() in {"1", "true", "yes", "on"}
            if not enable_subprocesses:
                return
            stack = AsyncExitStack()
            await stack.__aenter__()
            try:
                enable_playwright = os.getenv("ENABLE_PLAYWRIGHT_MCP", "true").strip().lower() in {
                    "1", "true", "yes", "on",
                }
                servers: list[tuple[str, StdioServerParameters]] = []
                if enable_playwright:
                    servers.append((
                        "playwright",
                        StdioServerParameters(
                            command="npx",
                            args=["-y", "@playwright/mcp@latest", "--browser=chrome"],
                        ),
                    ))
                servers.append((
                    "youtube",
                    StdioServerParameters(
                        # Run the repository-owned MCP server through the Python
                        # interpreter already hosting FastAPI. This avoids the
                        # unsigned uv cache entry-point blocked by App Control.
                        command=sys.executable,
                        args=[str(Path(__file__).with_name("youtube_stdio.py"))],
                        cwd=str(Path(__file__).resolve().parent),
                    ),
                ))
                for server_name, params in servers:
                    try:
                        read, write = await stack.enter_async_context(stdio_client(params))
                        session = await stack.enter_async_context(ClientSession(read, write))
                        await session.initialize()
                        self.sessions[server_name] = session
                        result = await session.list_tools()
                        for tool in result.tools:
                            name = tool.name
                            if server_name == "playwright":
                                if name == "browser_run_code_unsafe" or name not in BROWSER_TOOLS:
                                    continue
                            elif not any(word in name.lower() for word in ("search", "transcript")):
                                continue
                            ollama_name = name
                            if ollama_name in self._tool_sessions:
                                ollama_name = f"{server_name}_{name}"
                            schema = tool.inputSchema or {"type": "object", "properties": {}}
                            self.tools.append({
                                "type": "function",
                                "function": {
                                    "name": ollama_name,
                                    "description": tool.description or "",
                                    "parameters": schema,
                                },
                            })
                            self._tool_sessions[ollama_name] = (session, name)
                    except Exception as exc:
                        self.startup_errors[server_name] = f"{type(exc).__name__}: {exc}"
                self._stack = stack
            except BaseException:
                await stack.aclose()
                self.sessions.clear()
                self.tools.clear()
                self._tool_sessions.clear()
                raise

    async def close(self) -> None:
        if self._stack is not None:
            await self._stack.aclose()
            self._stack = None
        self.sessions.clear()
        self.tools.clear()
        self._tool_sessions.clear()
        self.startup_errors.clear()

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> str:
        safe_args = validate_mcp_tool_call(name, arguments, set(self._tool_sessions.keys()))
        session, mcp_name = self._tool_sessions[name]
        result = await session.call_tool(mcp_name, arguments=safe_args)
        if result.isError:
            raise RuntimeError("MCP tool returned an error")
        if result.structuredContent is not None:
            return json.dumps(result.structuredContent, ensure_ascii=False, default=str)
        return "\n".join(
            item.text if hasattr(item, "text") else json.dumps(item.model_dump(), ensure_ascii=False, default=str)
            for item in result.content
        )


mcp_manager = MCPManager()


class _VisiblePageText(HTMLParser):
    """Extract readable page text while skipping code and page chrome."""

    _SKIP_TAGS = {"script", "style", "noscript", "svg", "nav", "footer", "header", "form"}
    _BLOCK_TAGS = {"p", "div", "section", "article", "li", "tr", "h1", "h2", "h3", "br"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self._SKIP_TAGS:
            self._skip_depth += 1
        elif not self._skip_depth and tag in self._BLOCK_TAGS:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self._SKIP_TAGS and self._skip_depth:
            self._skip_depth -= 1
        elif not self._skip_depth and tag in self._BLOCK_TAGS:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip_depth and data.strip():
            self.parts.append(data.strip())

    def text(self) -> str:
        return re.sub(r"[ \t]+", " ", " ".join(self.parts)).strip()


def _needs_live_search(message: str) -> bool:
    """Detect requests that cannot be answered reliably from model memory."""
    requested_year = re.search(r"\b(?:19|20)\d{2}\b", message)
    if (
        requested_year
        and int(requested_year.group(0)) < date.today().year
        and not CURRENT_DATA_RE.search(message)
    ):
        return False
    return bool(
        CURRENT_DATA_RE.search(message)
        or MARKET_PRICE_RE.search(message)
        or RESEARCH_QUERY_RE.search(message)
        or NEWS_QUERY_RE.search(message)
    )


def _search_query_for_live_fact(message: str) -> str:
    """Turn conversational market-price wording into a concise search query."""
    asset_match = re.search(r"\b(gold|silver|platinum|palladium|bitcoin|btc)\b", message, re.IGNORECASE)
    if not asset_match:
        query = re.sub(
            r"\b(current(?:ly)?|latest|today|right now|as of now|live|please|what is|tell me)\b",
            " ",
            message,
            flags=re.IGNORECASE,
        ).strip()
        if (RESEARCH_QUERY_RE.search(message) or NEWS_QUERY_RE.search(message)) and not re.search(r"\b20\d{2}\b", message):
            query = f"{query} {date.today().strftime('%B %Y')}".strip()
        return query

    asset = asset_match.group(1).lower()
    if asset == "btc":
        asset = "bitcoin"
    tokens = [asset, "rate" if asset in {"gold", "silver", "platinum", "palladium"} else "price", "today"]
    if re.search(r"\bindia\b", message, re.IGNORECASE):
        tokens.append("India")
    elif re.search(r"\b(usa|united states|us)\b", message, re.IGNORECASE):
        tokens.append("USA")
    elif re.search(r"\b(united kingdom|uk|britain)\b", message, re.IGNORECASE):
        tokens.append("UK")
    if re.search(r"\b(kg|kilogram|kilograms)\b", message, re.IGNORECASE):
        tokens.append("1 kg")
    elif re.search(r"\b(ounce|ounces|oz|troy)\b", message, re.IGNORECASE):
        tokens.append("per ounce")
    else:
        grams = re.search(r"\b(\d+(?:\.\d+)?)\s*(?:g|gram|grams)\b", message, re.IGNORECASE)
        if grams:
            tokens.append(f"per {grams.group(1)}g")
    if re.search(r"\b(inr|rupees?|₹)\b", message, re.IGNORECASE) or "India" in tokens:
        tokens.append("INR")
    elif re.search(r"\b(usd|dollars?|\$)\b", message, re.IGNORECASE):
        tokens.append("USD")
    elif re.search(r"\b(gbp|pounds?|£)\b", message, re.IGNORECASE):
        tokens.append("GBP")
    return " ".join(tokens)


def _search_results_fallback(evidence: str) -> str:
    """Show retrieved source snippets when the model only narrates searching."""
    results = []
    for block in re.split(r"\n\s*\n(?=Title: )", evidence):
        title_match = re.search(r"^Title: ([^\n]+)", block, re.MULTILINE)
        url_match = re.search(r"^URL: (https?://[^\s]+)", block, re.MULTILINE)
        snippet_match = re.search(r"^Search snippet: ([^\n]+)", block, re.MULTILINE)
        if title_match and url_match and snippet_match and snippet_match.group(1).strip():
            results.append(
                f"- [{title_match.group(1).strip()}]({url_match.group(1)}): "
                f"{snippet_match.group(1).strip()}"
            )
    if results:
        return "I found these relevant results:\n\n" + "\n".join(results[:4])
    return "I searched the web, but couldn't retrieve enough readable information to answer reliably."


def _validate_live_evidence(evidence: str) -> dict[str, Any]:
    """Require a real source URL and readable page content before grounding an answer."""
    urls = re.findall(r"^URL: (https?://\S+)", evidence, re.MULTILINE)
    page_blocks = re.findall(
        r"Visible source page text:\n(.*?)(?=\n\nTitle:|\Z)", evidence, re.DOTALL
    )
    readable_pages = [
        block.strip() for block in page_blocks
        if block.strip() and block.strip().lower() != "could not read source page text."
    ]
    browser_result = re.search(
        r"(?:Visible news search results|Visible search page):\n(.{120,})",
        evidence,
        re.DOTALL,
    )
    passed = bool(urls and (any(len(page) >= 120 for page in readable_pages) or browser_result))
    return {
        "status": "passed" if passed else "insufficient",
        "sources": len(set(urls)),
        "readable_pages": sum(len(page) >= 120 for page in readable_pages),
        "retrieved_at": datetime.now().astimezone().isoformat(),
    }


def _verified_today_price_answer(message: str, evidence: str) -> str | None:
    """Format a dated bullion quote directly from visible source page text."""
    asset_match = re.search(r"\b(gold|silver|platinum|palladium)\b", message, re.IGNORECASE)
    if not asset_match or not re.search(r"\b(kg|kilogram|kilograms)\b", message, re.IGNORECASE):
        return None
    if not re.search(r"\bindia\b", message, re.IGNORECASE) or re.search(r"\b(usd|dollars?|\$|gbp|pounds?|eur|aed)\b", message, re.IGNORECASE):
        return None
    asset = asset_match.group(1).lower()
    today = date.today()
    blocks = re.split(r"\n\n(?=Title:)", evidence)
    quotes: list[tuple[str, str, str]] = []
    for block in blocks:
        title_match = re.search(r"(?:^|\n)Title: ([^\n]+)", block)
        url_match = re.search(r"^URL: ([^\n]+)", block, re.MULTILINE)
        page_match = re.search(r"Visible source page text:\n(.*)", block, re.DOTALL)
        if not (title_match and url_match and page_match):
            continue
        title, url, page_text = title_match.group(1), url_match.group(1), page_match.group(1)
        if not re.search(rf"\b{re.escape(asset)}\b", title + " " + page_text, re.IGNORECASE):
            continue

        source_date = None
        date_region = title + " " + page_text[:1200]
        date_patterns = (
            r"\b(\d{1,2}\s+[A-Za-z]{3,9}\s+20\d{2})\b",
            r"\b([A-Za-z]{3,9}\s+\d{1,2},?\s+20\d{2})\b",
            r"\b(\d{1,2}[/-]\d{1,2}[/-]20\d{2})\b",
        )
        for pattern in date_patterns:
            match = re.search(pattern, date_region)
            if match:
                for fmt in (
                    "%d %B %Y", "%d %b %Y", "%B %d %Y", "%B %d, %Y",
                    "%b %d %Y", "%b %d, %Y", "%d/%m/%Y", "%d-%m-%Y",
                ):
                    try:
                        source_date = datetime.strptime(match.group(1).replace(",", ""), fmt).date()
                        break
                    except ValueError:
                        continue
                if source_date:
                    break
        if source_date != today:
            continue

        price_match = re.search(
            r"(?:₹|INR|Rs\.?\s*)\s*([0-9][0-9,]*(?:\.\d+)?)\s*(?:per\s*)?(?:kilogram|kg)\b|"
            r"(?:kilogram|kg)\s*(?:[:|=\-]\s*)?(?:₹|INR|Rs\.?\s*)\s*([0-9][0-9,]*(?:\.\d+)?)",
            page_text,
            re.IGNORECASE,
        )
        if price_match:
            amount = price_match.group(1) or price_match.group(2)
            quotes.append((title, url, amount))

    if not quotes:
        return None
    formatted_date = today.strftime("%-d %B %Y") if os.name != "nt" else today.strftime("%d %B %Y").lstrip("0")
    if len(quotes) == 1:
        title, url, amount = quotes[0]
        return (
            f"{asset.title()} in India is listed at ₹{amount} per kg on {formatted_date}, "
            f"according to [{title}]({url}). Rates can vary by source, purity, and local charges."
        )
    entries = "\n".join(f"- [{title}]({url}): ₹{amount} per kg" for title, url, amount in quotes)
    values = {amount for _, _, amount in quotes}
    note = "The sources agree." if len(values) == 1 else "The sources differ, so treat these as source-specific indicative rates."
    return f"Today's {asset} rates in India, dated {formatted_date}:\n{entries}\n\n{note}"


async def _prefetch_live_search(message: str) -> tuple[str, list[str]]:
    """Search through Chrome MCP first for news, then enrich with free Bing RSS."""
    is_news_query = bool(NEWS_QUERY_RE.search(message))
    browser_evidence = ""
    tools_called: list[str] = []
    # Direct RSS retrieval is much faster and more reliable than waiting for the
    # isolated browser session. Keep browser MCP as a fallback for blocked feeds
    # or pages that need interactive inspection.
    if (
        is_news_query
        and os.getenv("CARRIERCOMPASS_BROWSER_FIRST_SEARCH", "0") == "1"
        and "browser_navigate" in mcp_manager._tool_sessions
    ):
        try:
            news_url = f"https://www.bing.com/news/search?q={quote_plus(message)}"
            navigation = await mcp_manager.call_tool("browser_navigate", {"url": news_url})
            tools_called.append("browser_navigate")
            snapshot = await mcp_manager.call_tool("browser_snapshot", {})
            tools_called.append("browser_snapshot")
            browser_evidence = (
                "Results opened in the configured Chrome Playwright MCP browser:\n"
                f"{navigation}\n\nVisible news search results:\n{snapshot}"
            )
        except Exception as exc:
            browser_evidence = f"Chrome MCP news search failed: {type(exc).__name__}. "

    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(20.0, connect=8.0), follow_redirects=True) as client:
            response = await client.get(
                "https://www.bing.com/news/search" if is_news_query else "https://www.bing.com/search",
                params={"format": "rss", "q": message},
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
            )
            response.raise_for_status()
        root = ET.fromstring(response.text)
        items = root.findall("./channel/item")
        selected = []
        for item in items:
            title = html.unescape(item.findtext("title", default="")).strip()
            link = item.findtext("link", default="").strip()
            description = html.unescape(item.findtext("description", default="")).strip()
            published = item.findtext("pubDate", default="").strip()
            parsed = urlsplit(link)
            if parsed.scheme in {"http", "https"} and parsed.netloc:
                selected.append({"title": title, "url": link, "description": description, "index_date": published})
        if is_news_query:
            def result_timestamp(item: dict[str, str]) -> float:
                try:
                    return parsedate_to_datetime(item["index_date"]).timestamp()
                except (TypeError, ValueError, OverflowError):
                    return float("-inf")

            selected.sort(key=result_timestamp, reverse=True)
        selected = selected[:4]
        if selected:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(10.0, connect=4.0), follow_redirects=True
            ) as source_client:
                async def read_source(item: dict[str, str]) -> str:
                    try:
                        page = await source_client.get(item["url"], headers={"User-Agent": "Mozilla/5.0"})
                        page.raise_for_status()
                        parser = _VisiblePageText()
                        parser.feed(page.text)
                        visible = parser.text()
                        asset_match = re.search(r"\b(gold|silver|platinum|palladium|bitcoin)\b", message, re.IGNORECASE)
                        if asset_match:
                            focused = re.search(
                                rf"(?:the\s+)?{asset_match.group(1)}\s+(?:price|rate)\s+in\s+[a-z ]+?\s+today\s+is\b",
                                visible,
                                re.IGNORECASE,
                            )
                            if focused:
                                visible = visible[max(0, focused.start() - 200):]
                        # Keep live-answer prompts small enough for local models to
                        # summarize promptly. The title, URL, snippet, and first
                        # readable section are enough for grounded answers.
                        return visible[:4_000]
                    except (httpx.HTTPError, ValueError):
                        return ""

                page_text = await asyncio.gather(*(read_source(item) for item in selected[:3]))
            sources = []
            for item, text in zip(selected[:3], page_text):
                sources.append(
                    f"Title: {item['title']}\nURL: {item['url']}\n"
                    f"Bing feed date (may not equal article publication date): {item['index_date'] or 'not shown'}\n"
                    f"Search snippet: {item['description']}\n"
                    f"Visible source page text:\n{text or 'Could not read source page text.'}"
                )
            evidence = "Live Bing search results and fetched source pages:\n\n" + "\n\n".join(sources)
            if browser_evidence:
                evidence = browser_evidence + "\n\n" + evidence
            return evidence, [*tools_called, "live_web_search"]
    except (httpx.HTTPError, ET.ParseError, OSError) as exc:
        feed_error = f"Bing RSS search unavailable: {type(exc).__name__}. "
    else:
        feed_error = "Bing RSS returned no usable results. "

    # Fall back to the Playwright search page when the compact feed is unavailable.
    if browser_evidence:
        return f"{feed_error}\n{browser_evidence}"[:16_000], tools_called
    if "browser_navigate" not in mcp_manager._tool_sessions:
        return feed_error + "The browser navigation tool is also unavailable.", tools_called
    try:
        search_path = "news/search" if is_news_query else "search"
        navigation = await mcp_manager.call_tool(
            "browser_navigate",
            {"url": f"https://www.bing.com/{search_path}?q={quote_plus(message)}"},
        )
        tools_called.append("browser_navigate")
        snapshot = await mcp_manager.call_tool("browser_snapshot", {})
        tools_called.append("browser_snapshot")
        evidence = feed_error + f"Bing search navigation result:\n{navigation}\n\nVisible search page:\n{snapshot}"
        return evidence[:16_000], tools_called
    except Exception as exc:
        return f"Live browser search failed: {type(exc).__name__}: {exc}", tools_called


async def _maybe_youtube_prefetch(message: str) -> tuple[str, list[str]]:
    """Run controlled YouTube search/transcript lookup for non-tool-calling cloud models."""
    if not re.search(r"\b(youtube|yt|video|transcript|captions?)\b", message, re.IGNORECASE):
        return "", []
    tools_called: list[str] = []
    evidence_parts: list[str] = []
    vid_match = re.search(r"(?:v=|youtu\.be/)([A-Za-z0-9_-]{11})", message)
    if vid_match:
        vid = vid_match.group(1)
        try:
            if "youtube_get_transcript" in mcp_manager._tool_sessions:
                transcript = await mcp_manager.call_tool(
                    "youtube_get_transcript", {"video_id": vid, "language": "en"}
                )
            else:
                try:
                    from .youtube_stdio import get_transcript as _yt_transcript
                except ImportError:
                    from youtube_stdio import get_transcript as _yt_transcript
                transcript = json.dumps(await _yt_transcript(vid, "en"), ensure_ascii=False)
            tools_called.append("youtube_get_transcript")
            evidence_parts.append(f"YouTube transcript for {vid}:\n{transcript[:4000]}")
        except Exception:
            pass
    else:
        cleaned_query = re.sub(
            r"\b(youtube|search|find|videos?|on|for|please|show|me)\b", " ", message, flags=re.IGNORECASE
        ).strip() or message[:120]
        try:
            if "youtube_search_videos" in mcp_manager._tool_sessions:
                results = await mcp_manager.call_tool(
                    "youtube_search_videos", {"query": cleaned_query[:120], "max_results": 5}
                )
            else:
                try:
                    from .youtube_stdio import search_videos as _yt_search
                except ImportError:
                    from youtube_stdio import search_videos as _yt_search
                results = json.dumps(await _yt_search(cleaned_query[:120], 5), ensure_ascii=False)
            tools_called.append("youtube_search_videos")
            evidence_parts.append(f"YouTube search results:\n{results[:4000]}")
        except Exception:
            pass
    return "\n\n".join(evidence_parts), tools_called


async def run_agent_with_mcp(
    message: str,
    model: str | None = None,
    history: list[dict[str, Any]] | None = None,
    system_prompt: str | None = None,
    mode: str = "auto",
    provider: str | None = None,
    allow_fallback: bool = False,
) -> dict[str, Any]:
    """Run bounded agent orchestration across Cloud AI (Cloudflare) or Local Ollama + MCP."""
    clock_answer = deterministic_time_answer(message)
    if clock_answer:
        return {
            "response": clock_answer,
            "tools_called": [],
            "provider": "system_clock",
            "model": "deterministic",
            "fallback_used": False,
        }

    try:
        await mcp_manager.start()
        chosen_provider, fallback_used, fallback_reason = await ai_router.select_provider(
            provider, allow_fallback=allow_fallback
        )
    except ProviderError as exc:
        return {
            "response": exc.message,
            "tools_called": [],
            "provider": provider or ai_router.configured_default(),
            "model": "",
            "error": exc.message,
            "error_reason": exc.reason,
            "status_code": exc.status_code,
        }

    needs_live_search = _needs_live_search(message)
    full_system_prompt = add_clock_context(SYSTEM_PROMPT)
    live_search_evidence = ""
    tools_called: list[str] = []
    research: dict[str, Any] | None = None
    logger.info(
        "[REQUEST] question=%r provider=%s live_research=%s mode=%s",
        message[:240], chosen_provider, needs_live_search, mode,
    )

    if needs_live_search:
        search_query = _search_query_for_live_fact(message)
        live_search_evidence, initial_tools = await _prefetch_live_search(search_query)
        tools_called.extend(initial_tools)
        research = _validate_live_evidence(live_search_evidence)
        logger.info(
            "[RESEARCH] status=%s sources=%s readable_pages=%s tools=%s",
            research["status"], research["sources"], research["readable_pages"], initial_tools,
        )
        if research["status"] != "passed":
            return {
                "response": "I couldn't verify the current information from a readable live source. I don't want to give you an outdated or potentially incorrect answer.",
                "tools_called": tools_called,
                "research": research,
                "provider": chosen_provider,
                "model": model or "",
                "fallback_used": fallback_used,
                "fallback_reason": fallback_reason,
            }
        verified_price = _verified_today_price_answer(message, live_search_evidence)
        if verified_price:
            return {
                "response": verified_price,
                "tools_called": tools_called,
                "research": research,
                "provider": chosen_provider,
                "model": model or "",
                "fallback_used": fallback_used,
                "fallback_reason": fallback_reason,
            }
        full_system_prompt += (
            "\n\nA live web search has already been performed for this request. Use the "
            "captured source evidence below. Answer the original question now: put the "
            "requested information first, then briefly explain it. For recommendations, "
            "give the strongest supported choice and alternatives by use case. Include "
            "source URLs as Markdown links and displayed dates, units, currency, and "
            "region when relevant. Do not narrate the search, "
            "say what you plan to do, or claim that you will search again. If the evidence "
            "does not establish the answer, state exactly what is missing instead of "
            "guessing.\n\n"
            f"Captured live search evidence:\n{live_search_evidence}"
        )
        if NEWS_QUERY_RE.search(message):
            full_system_prompt += (
                "\nFor this news or public-figure update question, prioritize results "
                "with the newest verifiable article dates. Separate confirmed reporting "
                "from speculation, and say when recent credible reporting was not found. "
                "Never present a search-feed date as the article's publication date."
            )

    if chosen_provider == "cloudflare" and not needs_live_search:
        yt_evidence, yt_tools = await _maybe_youtube_prefetch(message)
        if yt_evidence:
            tools_called.extend(yt_tools)
            full_system_prompt += (
                "\n\nYouTube tool results fetched by the backend for this request:\n"
                f"{yt_evidence}\n\nUse these actual results and URLs in your answer."
            )

    if system_prompt:
        full_system_prompt += f"\n\nAdditional guidance:\n{system_prompt}"

    messages: list[dict[str, Any]] = [{"role": "system", "content": full_system_prompt}]
    messages.extend(
        {"role": entry["role"], "content": entry.get("content", "")}
        for entry in (history or [])
        if entry.get("role") in {"user", "assistant"}
    )
    messages.append({"role": "user", "content": message})

    # Cloud AI (Cloudflare Workers AI) execution path with explicit error & optional review
    if chosen_provider == "cloudflare":
        try:
            chat_res, used_fb, fb_reason = await ai_router.chat(
                messages,
                provider="cloudflare",
                model=model,
                allow_fallback=allow_fallback,
                temperature=0.3,
                max_tokens=1400,
            )
            answer = chat_res.content.strip()
            actual_provider = chat_res.provider
            actual_model = chat_res.model
            if used_fb:
                fallback_used = True
                fallback_reason = fb_reason or fallback_reason
            if needs_live_search and (not answer or SEARCH_PROMISE_RE.search(answer)):
                answer = _search_results_fallback(live_search_evidence)

            collaborate = bool(mode == "expert" or COLLABORATION_QUERY_RE.search(message))
            if collaborate and answer:
                review_prompt = (
                    "Independently review this assistant draft for factual errors, missing caveats, "
                    "bad reasoning, and whether it answers the user's request. Use only claims and "
                    "evidence already present in the draft; do not add unsupported facts or pretend "
                    "you verified external sources. Preserve useful Markdown links and code. Return "
                    "the corrected final answer directly.\n\n"
                    f"User request:\n{message}\n\nDraft answer:\n{answer}"
                )
                try:
                    review_res, _, _ = await ai_router.chat(
                        [
                            {"role": "system", "content": "You are an independent accuracy reviewer. Be conservative and evidence-bound."},
                            {"role": "user", "content": review_prompt},
                        ],
                        provider=actual_provider,
                        model=actual_model,
                        allow_fallback=False,
                        temperature=0.2,
                        max_tokens=1400,
                    )
                    if review_res.content.strip():
                        return {
                            "response": review_res.content.strip(),
                            "tools_called": tools_called,
                            "collaboration": {"used": True, "review_completed": True},
                            "research": research,
                            "provider": actual_provider,
                            "model": actual_model,
                            "fallback_used": fallback_used,
                            "fallback_reason": fallback_reason,
                        }
                except ProviderError:
                    return {
                        "response": answer,
                        "tools_called": tools_called,
                        "collaboration": {"used": True, "review_completed": False},
                        "research": research,
                        "provider": actual_provider,
                        "model": actual_model,
                        "fallback_used": fallback_used,
                        "fallback_reason": fallback_reason,
                    }
            return {
                "response": answer,
                "tools_called": tools_called,
                "collaboration": {"used": False},
                "research": research,
                "provider": actual_provider,
                "model": actual_model,
                "fallback_used": fallback_used,
                "fallback_reason": fallback_reason,
            }
        except ProviderError as exc:
            return {
                "response": exc.message,
                "tools_called": tools_called,
                "research": research,
                "provider": "cloudflare",
                "model": model or ai_router.cloudflare.default_model(),
                "error": exc.message,
                "error_reason": exc.reason,
                "status_code": exc.status_code,
            }

    # Local Ollama + MCP tool execution path (preserving 8B VRAM settings)
    try:
        async with httpx.AsyncClient(timeout=5.0) as discovery_client:
            model_candidates = await ranked_ollama_models(discovery_client, OLLAMA_URL, model)
        if not model_candidates:
            return {
                "response": "The local assistant is temporarily unavailable because no supported Ollama model is ready.",
                "tools_called": tools_called,
                "provider": "ollama",
                "model": "",
                "error": "No eligible local Ollama model is ready.",
                "error_reason": "unavailable",
                "status_code": 503,
            }
        primary_model = model_candidates[0]
        if needs_live_search:
            primary_model = next(
                (name for name in ("llama3.2:3b", "qwen2.5:3b", "phi3:mini") if name in model_candidates),
                primary_model,
            )
        review_model = next((candidate for candidate in model_candidates[1:] if candidate != primary_model), None)
        collaborate = bool(review_model and (mode == "expert" or COLLABORATION_QUERY_RE.search(message)))
        used_model = primary_model

        async with httpx.AsyncClient(timeout=httpx.Timeout(300.0, connect=10.0)) as client:
            search_narration_retried = False
            fallback_candidates = [primary_model, *[c for c in model_candidates if c != primary_model]]
            active_model_index = 0
            use_tools = (not needs_live_search) and bool(TOOL_INTENT_RE.search(message))
            ctx_size = 6144 if (needs_live_search or use_tools) else 4096
            for _ in range(MAX_AGENT_STEPS):
                current_model = fallback_candidates[min(active_model_index, len(fallback_candidates) - 1)]
                try:
                    response = await client.post(
                        f"{OLLAMA_URL}/api/chat",
                        json={
                            "model": current_model,
                            "messages": messages,
                            "stream": False,
                            "think": False,
                            "keep_alive": "10m",
                            "options": {
                                "num_ctx": ctx_size,
                                "temperature": 0.3,
                            },
                            "tools": mcp_manager.tools if use_tools else [],
                        },
                    )
                    response.raise_for_status()
                    used_model = current_model
                except (httpx.TimeoutException, httpx.HTTPStatusError, httpx.ConnectError) as exc:
                    if active_model_index + 1 < len(fallback_candidates):
                        logger.warning("[FALLBACK] model=%s failed (%s); retrying next local model", current_model, type(exc).__name__)
                        active_model_index += 1
                        continue
                    raise
                assistant = response.json().get("message", {})
                messages.append(assistant)
                calls = assistant.get("tool_calls") or []
                if not calls:
                    answer = assistant.get("content", "").strip()
                    if needs_live_search and SEARCH_PROMISE_RE.search(answer) and not search_narration_retried:
                        search_narration_retried = True
                        messages.append({
                            "role": "user",
                            "content": (
                                "The live browser search was already performed and its visible results "
                                "are in the system context. Answer directly from that evidence now. "
                                "If it does not establish the requested facts, state what you could "
                                "not verify. Do not respond with a plan or promise."
                            ),
                        })
                        continue
                    if needs_live_search and (SEARCH_PROMISE_RE.search(answer) or not answer):
                        answer = _search_results_fallback(live_search_evidence)
                    if collaborate and answer:
                        review_prompt = (
                            "Independently review this assistant draft for factual errors, missing caveats, "
                            "bad reasoning, and whether it answers the user's request. Use only claims and "
                            "evidence already present in the draft; do not add unsupported facts or pretend "
                            "you verified external sources. Preserve useful Markdown links and code. Return "
                            "the corrected final answer directly. If the draft is already sound, return it "
                            "with only necessary improvements.\n\n"
                            f"User request:\n{message}\n\nDraft answer:\n{answer}"
                        )
                        try:
                            review_response = await client.post(
                                f"{OLLAMA_URL}/api/chat",
                                json={
                                    "model": review_model,
                                    "messages": [
                                        {"role": "system", "content": "You are an independent accuracy reviewer. Be conservative and evidence-bound."},
                                        *[
                                            {"role": entry["role"], "content": str(entry.get("content", ""))[:4000]}
                                            for entry in (history or [])[-6:]
                                            if entry.get("role") in {"user", "assistant"}
                                        ],
                                        {"role": "user", "content": review_prompt},
                                    ],
                                    "stream": False,
                                    "think": False,
                                    "keep_alive": 0,
                                    "options": {"num_ctx": 8192, "temperature": 0.2},
                                },
                                timeout=httpx.Timeout(180.0, connect=10.0),
                            )
                            review_response.raise_for_status()
                            reviewed = review_response.json().get("message", {}).get("content", "").strip()
                            if reviewed:
                                return {
                                    "response": reviewed,
                                    "tools_called": tools_called,
                                    "collaboration": {"used": True, "review_completed": True},
                                    "research": research,
                                    "provider": "ollama",
                                    "model": used_model,
                                    "fallback_used": fallback_used,
                                    "fallback_reason": fallback_reason,
                                }
                        except (httpx.HTTPError, ValueError, KeyError, TypeError):
                            pass
                        return {
                            "response": answer,
                            "tools_called": tools_called,
                            "collaboration": {"used": True, "review_completed": False},
                            "research": research,
                            "provider": "ollama",
                            "model": used_model,
                            "fallback_used": fallback_used,
                            "fallback_reason": fallback_reason,
                        }
                    return {
                        "response": answer,
                        "tools_called": tools_called,
                        "collaboration": {"used": False},
                        "research": research,
                        "provider": "ollama",
                        "model": used_model,
                        "fallback_used": fallback_used,
                        "fallback_reason": fallback_reason,
                    }
                for call in calls:
                    function = call.get("function", {})
                    name = function.get("name", "")
                    arguments = function.get("arguments") or {}
                    tools_called.append(name)
                    try:
                        output = await mcp_manager.call_tool(name, arguments)
                    except Exception as exc:
                        output = f"Tool error: {type(exc).__name__}: {exc}"
                    messages.append({"role": "tool", "tool_name": name, "content": output})
        return {
            "response": "I couldn't complete the request within the tool-call limit.",
            "tools_called": tools_called,
            "research": research,
            "provider": "ollama",
            "model": used_model,
            "fallback_used": fallback_used,
            "fallback_reason": fallback_reason,
        }
    except (httpx.TimeoutException, httpx.ConnectError, httpx.HTTPStatusError, OSError, RuntimeError) as exc:
        return {
            "response": f"The local agent is temporarily unavailable: {type(exc).__name__}.",
            "tools_called": tools_called,
            "provider": "ollama",
            "model": model or "",
            "error": f"Local agent error: {type(exc).__name__}.",
            "error_reason": "unavailable",
            "status_code": 503,
        }
    except Exception as exc:
        return {
            "response": f"The local agent is temporarily unavailable: {type(exc).__name__}.",
            "tools_called": tools_called,
            "provider": "ollama",
            "model": model or "",
            "error": f"Local agent error: {type(exc).__name__}.",
            "error_reason": "unavailable",
            "status_code": 503,
        }


async def stream_agent_with_mcp(
    message: str,
    model: str | None = None,
    history: list[dict[str, Any]] | None = None,
    system_prompt: str | None = None,
    mode: str = "auto",
    provider: str | None = None,
    allow_fallback: bool = False,
):
    """Yield normalized SSE event dicts: meta, token, done, or error."""
    clock_answer = deterministic_time_answer(message)
    if clock_answer:
        yield {
            "type": "meta",
            "provider": "system_clock",
            "model": "deterministic",
            "fallback_used": False,
            "fallback_reason": "",
            "tools_called": [],
            "research": None,
        }
        yield {"type": "token", "token": clock_answer}
        yield {"type": "done", "text": clock_answer}
        return

    # Requests needing MCP multi-step tool calling or Expert review use the bounded
    # orchestration loop and stream the verified result cleanly.
    if mode == "expert" or (
        (provider or "").strip().lower() == "ollama"
        and TOOL_INTENT_RE.search(message)
        and not _needs_live_search(message)
    ):
        result = await run_agent_with_mcp(
            message,
            model=model,
            history=history,
            system_prompt=system_prompt,
            mode=mode,
            provider=provider,
            allow_fallback=allow_fallback,
        )
        if result.get("error"):
            yield {
                "type": "error",
                "error": result["error"],
                "error_reason": result.get("error_reason", "provider_error"),
                "provider": result.get("provider", ""),
            }
            return
        yield {
            "type": "meta",
            "provider": result.get("provider", ""),
            "model": result.get("model", ""),
            "fallback_used": bool(result.get("fallback_used")),
            "fallback_reason": result.get("fallback_reason", ""),
            "tools_called": result.get("tools_called", []),
            "research": result.get("research"),
            "collaboration": result.get("collaboration"),
        }
        text = result.get("response", "")
        if text:
            yield {"type": "token", "token": text}
        yield {"type": "done", "text": text}
        return

    await mcp_manager.start()
    needs_live_search = _needs_live_search(message)
    full_system_prompt = add_clock_context(SYSTEM_PROMPT)
    tools_called: list[str] = []
    research: dict[str, Any] | None = None
    live_search_evidence = ""

    if needs_live_search:
        search_query = _search_query_for_live_fact(message)
        live_search_evidence, initial_tools = await _prefetch_live_search(search_query)
        tools_called.extend(initial_tools)
        research = _validate_live_evidence(live_search_evidence)
        if research["status"] != "passed":
            text = "I couldn't verify the current information from a readable live source. I don't want to give you an outdated or potentially incorrect answer."
            yield {
                "type": "meta",
                "provider": provider or ai_router.configured_default(),
                "model": model or "",
                "fallback_used": False,
                "fallback_reason": "",
                "tools_called": tools_called,
                "research": research,
            }
            yield {"type": "token", "token": text}
            yield {"type": "done", "text": text}
            return
        verified_price = _verified_today_price_answer(message, live_search_evidence)
        if verified_price:
            yield {
                "type": "meta",
                "provider": provider or ai_router.configured_default(),
                "model": model or "",
                "fallback_used": False,
                "fallback_reason": "",
                "tools_called": tools_called,
                "research": research,
            }
            yield {"type": "token", "token": verified_price}
            yield {"type": "done", "text": verified_price}
            return
        full_system_prompt += (
            "\n\nA live web search has already been performed for this request. Use the "
            "captured source evidence below. Answer the original question now with clickable "
            "Markdown source links.\n\nCaptured live search evidence:\n"
            f"{live_search_evidence}"
        )
    else:
        yt_evidence, yt_tools = await _maybe_youtube_prefetch(message)
        if yt_evidence:
            tools_called.extend(yt_tools)
            full_system_prompt += f"\n\nYouTube results:\n{yt_evidence}"

    if system_prompt:
        full_system_prompt += f"\n\nAdditional guidance:\n{system_prompt}"

    messages: list[dict[str, Any]] = [{"role": "system", "content": full_system_prompt}]
    messages.extend(
        {"role": entry["role"], "content": entry.get("content", "")}
        for entry in (history or [])
        if entry.get("role") in {"user", "assistant"}
    )
    messages.append({"role": "user", "content": message})

    try:
        routed = await ai_router.stream_chat(
            messages,
            provider=provider,
            model=model,
            allow_fallback=allow_fallback,
            temperature=0.3,
            max_tokens=1400,
            num_ctx=6144 if needs_live_search else 4096,
        )
        yield {
            "type": "meta",
            "provider": routed.provider,
            "model": routed.model,
            "fallback_used": routed.fallback_used,
            "fallback_reason": routed.fallback_reason,
            "tools_called": tools_called,
            "research": research,
        }
        collected: list[str] = []
        async for token in routed.chunks:
            collected.append(token)
            yield {"type": "token", "token": token}
        final_text = "".join(collected).strip()
        if not final_text:
            raise ProviderError("The assistant returned an empty response.", reason="empty", provider=routed.provider)
        yield {"type": "done", "text": final_text}
    except ProviderError as exc:
        yield {
            "type": "error",
            "error": exc.message,
            "error_reason": exc.reason,
            "provider": exc.provider or provider or "",
        }
    except Exception:
        yield {
            "type": "error",
            "error": "Your assistant could not complete this request. Please try again shortly.",
            "error_reason": "unavailable",
            "provider": provider or "",
        }
