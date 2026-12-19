"""Small no-key YouTube MCP server implemented with the installed MCP SDK.

It reads YouTube's public search/watch pages and caption tracks using httpx.
It intentionally avoids the uvx/youtube-mcp-server executable that Windows
Application Control blocks on this machine.
"""

from __future__ import annotations

import asyncio
import json
import re
import xml.etree.ElementTree as ET
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import TextContent, Tool

SERVER = Server("youtube-public-mcp", instructions=(
    "Search public YouTube results and retrieve available captions without an API key. "
    "Search results and captions are public web data and can be incomplete."
))
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}
MAX_RESPONSE_CHARS = 18_000


def _decode_assignment(page: str, name: str) -> Any:
    """Decode a JSON object assigned by YouTube in its HTML page."""
    match = re.search(rf"(?:var\s+)?{re.escape(name)}\s*=\s*", page)
    if not match:
        raise ValueError(f"YouTube page did not contain {name}")
    start = page.find("{", match.end())
    if start < 0:
        raise ValueError(f"YouTube page contained no JSON object for {name}")
    try:
        value, _ = json.JSONDecoder().raw_decode(page[start:])
        return value
    except json.JSONDecodeError as exc:
        raise ValueError(f"Could not parse YouTube {name} data") from exc


def _collect_video_renderers(value: Any, output: list[dict[str, Any]]) -> None:
    if isinstance(value, dict):
        renderer = value.get("videoRenderer")
        if isinstance(renderer, dict):
            output.append(renderer)
        for child in value.values():
            _collect_video_renderers(child, output)
    elif isinstance(value, list):
        for child in value:
            _collect_video_renderers(child, output)


def _text(value: Any) -> str:
    if isinstance(value, dict):
        if isinstance(value.get("simpleText"), str):
            return value["simpleText"]
        runs = value.get("runs")
        if isinstance(runs, list):
            return "".join(str(run.get("text", "")) for run in runs if isinstance(run, dict))
    return ""


async def search_videos(query: str, max_results: int = 5) -> list[dict[str, str]]:
    if not query or not query.strip():
        raise ValueError("query must not be empty")
    count = max(1, min(int(max_results), 10))
    async with httpx.AsyncClient(timeout=20, follow_redirects=True, headers=HEADERS) as client:
        response = await client.get(
            "https://www.youtube.com/results",
            params={"search_query": query.strip()},
        )
        response.raise_for_status()
    initial = _decode_assignment(response.text, "ytInitialData")
    renderers: list[dict[str, Any]] = []
    _collect_video_renderers(initial, renderers)
    results: list[dict[str, str]] = []
    seen: set[str] = set()
    for video in renderers:
        video_id = video.get("videoId")
        if not isinstance(video_id, str) or video_id in seen:
            continue
        seen.add(video_id)
        results.append({
            "video_id": video_id,
            "title": _text(video.get("title")),
            "channel": _text(video.get("ownerText")),
            "published": _text(video.get("publishedTimeText")),
            "duration": _text(video.get("lengthText")),
            "url": f"https://www.youtube.com/watch?v={video_id}",
        })
        if len(results) >= count:
            break
    return results


def _captions_from_json3(data: Any) -> str:
    parts: list[str] = []
    if isinstance(data, dict):
        for event in data.get("events", []):
            if not isinstance(event, dict):
                continue
            text = "".join(
                str(segment.get("utf8", ""))
                for segment in event.get("segs", [])
                if isinstance(segment, dict)
            )
            if text.strip():
                parts.append(text.strip())
    return "\n".join(parts)


def _captions_from_xml(data: str) -> str:
    root = ET.fromstring(data)
    return "\n".join(
        "".join(node.itertext()).strip()
        for node in root.findall(".//text")
        if "".join(node.itertext()).strip()
    )


async def get_transcript(video_id: str, language: str = "en") -> dict[str, str]:
    video_id = video_id.strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", video_id):
        raise ValueError("video_id must be an 11-character YouTube video ID")
    async with httpx.AsyncClient(timeout=20, follow_redirects=True, headers=HEADERS) as client:
        page_response = await client.get(f"https://www.youtube.com/watch?v={video_id}")
        page_response.raise_for_status()
        player = _decode_assignment(page_response.text, "ytInitialPlayerResponse")
        tracks = (
            player.get("captions", {})
            .get("playerCaptionsTracklistRenderer", {})
            .get("captionTracks", [])
        )
        if not tracks:
            raise ValueError("No captions are available for this video")
        language_prefix = language.casefold().replace("_", "-").split("-")[0]
        track = next(
            (item for item in tracks if item.get("languageCode", "").casefold().startswith(language_prefix)),
            None,
        )
        if track is None:
            track = next((item for item in tracks if item.get("kind") != "asr"), tracks[0])
        caption_url = track.get("baseUrl")
        if not isinstance(caption_url, str):
            raise ValueError("YouTube caption track did not include a URL")
        parsed = urlsplit(caption_url)
        query = dict(parse_qsl(parsed.query, keep_blank_values=True))
        query["fmt"] = "json3"
        captions_response = await client.get(urlunsplit((parsed.scheme, parsed.netloc, parsed.path, urlencode(query), parsed.fragment)))
        captions_response.raise_for_status()
        try:
            transcript = _captions_from_json3(captions_response.json())
        except (ValueError, json.JSONDecodeError):
            transcript = _captions_from_xml(captions_response.text)
    if not transcript.strip():
        raise ValueError("YouTube returned an empty transcript")
    return {
        "video_id": video_id,
        "language": str(track.get("languageCode", language)),
        "transcript": transcript[:MAX_RESPONSE_CHARS],
        "truncated": str(len(transcript) > MAX_RESPONSE_CHARS).lower(),
    }


@SERVER.list_tools()
async def list_tools() -> list[Tool]:
    return [
        Tool(
            name="youtube_search_videos",
            description="Search public YouTube videos without an API key.",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Video search query."},
                    "max_results": {"type": "integer", "minimum": 1, "maximum": 10, "default": 5},
                },
                "required": ["query"],
            },
        ),
        Tool(
            name="youtube_get_transcript",
            description="Retrieve available public captions for a YouTube video by its 11-character ID.",
            inputSchema={
                "type": "object",
                "properties": {
                    "video_id": {"type": "string", "description": "The 11-character YouTube video ID."},
                    "language": {"type": "string", "default": "en", "description": "Preferred caption language, such as en."},
                },
                "required": ["video_id"],
            },
        ),
    ]


@SERVER.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[TextContent]:
    if name == "youtube_search_videos":
        result: Any = await search_videos(
            str(arguments.get("query", "")), arguments.get("max_results", 5)
        )
    elif name == "youtube_get_transcript":
        result = await get_transcript(
            str(arguments.get("video_id", "")), str(arguments.get("language", "en"))
        )
    else:
        raise ValueError(f"Unknown YouTube tool: {name}")
    return [TextContent(type="text", text=json.dumps(result, ensure_ascii=False))]


async def main() -> None:
    async with stdio_server() as (read_stream, write_stream):
        await SERVER.run(
            read_stream,
            write_stream,
            SERVER.create_initialization_options(),
        )


if __name__ == "__main__":
    asyncio.run(main())
