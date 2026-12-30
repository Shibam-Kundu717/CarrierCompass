import json
import os
import sqlite3
import uuid
import asyncio
from io import BytesIO
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
import httpx
from PIL import Image, UnidentifiedImageError

try:
    from .ollama_models import ranked_ollama_models
except ImportError:
    from ollama_models import ranked_ollama_models

try:
    from .mcp_bridge import mcp_manager, run_agent_with_mcp, stream_agent_with_mcp
except ImportError:
    from mcp_bridge import mcp_manager, run_agent_with_mcp, stream_agent_with_mcp

try:
    from .time_service import add_clock_context, deterministic_time_answer
except ImportError:
    from time_service import add_clock_context, deterministic_time_answer

try:
    from .security import (
        MAX_MESSAGE_CHARS,
        MAX_SYSTEM_PROMPT_CHARS,
        ai_rate_limiter,
        client_rate_key,
        parse_cors_origins,
        resolve_client_id,
    )
    from .services.ai_router import ai_router
except ImportError:
    from security import (
        MAX_MESSAGE_CHARS,
        MAX_SYSTEM_PROMPT_CHARS,
        ai_rate_limiter,
        client_rate_key,
        parse_cors_origins,
        resolve_client_id,
    )
    from services.ai_router import ai_router


@asynccontextmanager
async def lifespan(_app):
    await mcp_manager.start()
    try:
        yield
    finally:
        await mcp_manager.close()


app = FastAPI(title="CarrierCompass API", version="1.2.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=parse_cors_origins(),
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_private_network_access_header(request, call_next):
    response = await call_next(request)
    if request.headers.get("access-control-request-private-network") == "true":
        response.headers["Access-Control-Allow-Private-Network"] = "true"
    return response

try:
    from .feature_api import router as feature_router
except ImportError:
    from feature_api import router as feature_router

app.include_router(feature_router)

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
COMFYUI_BASE_URL = os.getenv("COMFYUI_BASE_URL", "http://127.0.0.1:8188").rstrip("/")
STARVECTOR_MODEL = os.getenv("STARVECTOR_GGUF", "starvector-8b-im2svg-full-q4_0.gguf")
STARVECTOR_LOADER_NODE = "StarVectorGGUFLoader"
STARVECTOR_GENERATOR_NODE = "StarVectorGGUFImageToSVG"
STARVECTOR_OUTPUT_NODE = "StarVectorGGUFTextPreview"
STARVECTOR_MAX_IMAGE_BYTES = 12 * 1024 * 1024
WHISPER_MODEL = "openai/whisper-large-v3"
WHISPER_MAX_AUDIO_BYTES = 25 * 1024 * 1024
DB_PATH = Path("/tmp/chat_history.db") if os.getenv("VERCEL") else (Path(__file__).parent / "chat_history.db")

# -----------------------------------------------------------------------------
# SQLite Database Initialization (Zero-Dependency Standard Library)
# -----------------------------------------------------------------------------
def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL DEFAULT 'demo-student',
                title TEXT NOT NULL,
                model TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        cols = {row[1] for row in conn.execute("PRAGMA table_info(conversations)")}
        if "user_id" not in cols:
            conn.execute("ALTER TABLE conversations ADD COLUMN user_id TEXT NOT NULL DEFAULT 'demo-student'")
        conn.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                model TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY(conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS care_logs (
                id TEXT PRIMARY KEY, student_id TEXT NOT NULL, event TEXT NOT NULL,
                route TEXT, score INTEGER NOT NULL DEFAULT 1, occurred_at TEXT NOT NULL
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS roadmap_progress (
                id TEXT PRIMARY KEY, student_id TEXT NOT NULL, milestone_id TEXT NOT NULL,
                note TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL,
                UNIQUE(student_id, milestone_id)
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS care_interventions (
                id TEXT PRIMARY KEY, care_log_id TEXT NOT NULL, note TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        conn.commit()

init_db()

# -----------------------------------------------------------------------------
# Request & Response Schemas
# -----------------------------------------------------------------------------
class ChatMessage(BaseModel):
    role: str  # "user" | "assistant"
    content: str

class ChatRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    conversation_id: Optional[str] = None
    history: Optional[list[ChatMessage]] = None  # Rolling multi-turn context
    system_prompt: Optional[str] = Field(default=None, max_length=MAX_SYSTEM_PROMPT_CHARS)
    provider: Optional[str] = None
    model: Optional[str] = None
    allow_fallback: bool = False

class CreateConversationRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=120)

class CareCheckRequest(BaseModel):
    student_id: str = "demo-student"
    event: str
    route: Optional[str] = None
    occurred_at: Optional[str] = None

class RoadmapProgressRequest(BaseModel):
    student_id: str = "demo-student"
    milestone_id: str
    note: str = ""

class CareInterventionRequest(BaseModel):
    care_log_id: str
    note: str = "Admin initiated a student check-in"

class AgentChatRequest(BaseModel):
    provider: str
    prompt: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    model: Optional[str] = None
    system_prompt: Optional[str] = Field(default=None, max_length=MAX_SYSTEM_PROMPT_CHARS)

class MCPChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    model: Optional[str] = None
    history: list = []
    system_prompt: Optional[str] = Field(default=None, max_length=MAX_SYSTEM_PROMPT_CHARS)
    mode: str = "auto"
    conversation_id: Optional[str] = None
    provider: Optional[str] = None
    allow_fallback: bool = False

class UnifiedAIChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    provider: Optional[str] = None
    model: Optional[str] = None
    history: list = []
    system_prompt: Optional[str] = Field(default=None, max_length=MAX_SYSTEM_PROMPT_CHARS)
    mode: str = "auto"
    stream: bool = True
    allow_fallback: bool = False
    conversation_id: Optional[str] = None


def _ensure_conversation(user_id: str, conversation_id: Optional[str], seed_title: str, model_name: str = "") -> tuple[str, list[dict]]:
    now = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cid = conversation_id
        if cid:
            row = conn.execute(
                "SELECT id, user_id FROM conversations WHERE id = ?",
                (cid,),
            ).fetchone()
            if not row or (row["user_id"] or "demo-student") != user_id:
                cid = None
        if not cid:
            title = seed_title.strip().replace("\n", " ")[:42] or "CarrierCompass AI chat"
            cid = f"conv_{uuid.uuid4().hex[:12]}"
            conn.execute(
                "INSERT INTO conversations (id, user_id, title, model, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                (cid, user_id, title, model_name, now, now),
            )
        rows = conn.execute(
            "SELECT role, content FROM messages WHERE conversation_id = ? ORDER BY created_at DESC LIMIT 20",
            (cid,),
        ).fetchall()
        conn.commit()
    return cid, [{"role": row["role"], "content": row["content"]} for row in reversed(rows)]


def _save_chat_message(conversation_id: str, role: str, content: str, model_name: str = "") -> None:
    now = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO messages (id, conversation_id, role, content, model, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (f"msg_{uuid.uuid4().hex[:12]}", conversation_id, role, content, model_name, now),
        )
        conn.execute(
            "UPDATE conversations SET updated_at = ?, model = COALESCE(NULLIF(?, ''), model) WHERE id = ?",
            (now, model_name, conversation_id),
        )
        conn.commit()


@app.get("/api/ai/providers")
@app.get("/api/ai/status")
async def ai_status(force: bool = False):
    return await ai_router.status(force=force)


@app.post("/api/ai/chat")
async def unified_ai_chat(req: UnifiedAIChatRequest, request: Request):
    if req.mode not in {"auto", "expert"}:
        raise HTTPException(status_code=422, detail="Choose Auto or Expert mode.")
    ai_rate_limiter.check(client_rate_key(request))
    user_id = resolve_client_id(request)
    cid, db_history = _ensure_conversation(user_id, req.conversation_id, req.message, req.model or "")
    history = [
        {"role": entry.get("role"), "content": str(entry.get("content", ""))[:MAX_MESSAGE_CHARS]}
        for entry in req.history[-20:]
        if isinstance(entry, dict) and entry.get("role") in {"user", "assistant"}
    ] or db_history
    _save_chat_message(cid, "user", req.message, req.model or "")

    if not req.stream:
        result = await run_agent_with_mcp(
            req.message,
            model=req.model,
            history=history,
            system_prompt=req.system_prompt,
            mode=req.mode,
            provider=req.provider,
            allow_fallback=req.allow_fallback,
        )
        if result.get("error"):
            raise HTTPException(status_code=int(result.get("status_code") or 503), detail=result["error"])
        _save_chat_message(cid, "assistant", result.get("response", ""), result.get("model", ""))
        result["conversation_id"] = cid
        return result

    async def event_stream():
        used_model = req.model or ""
        async for event in stream_agent_with_mcp(
            req.message,
            model=req.model,
            history=history,
            system_prompt=req.system_prompt,
            mode=req.mode,
            provider=req.provider,
            allow_fallback=req.allow_fallback,
        ):
            etype = event.get("type")
            if etype == "meta":
                used_model = event.get("model") or used_model
                yield f"data: {json.dumps({'conversation_id': cid, 'provider': event.get('provider'), 'model': used_model, 'fallback_used': event.get('fallback_used', False), 'fallback_reason': event.get('fallback_reason', ''), 'tools_called': event.get('tools_called', []), 'research': event.get('research'), 'collaboration': event.get('collaboration')})}\n\n"
            elif etype == "token":
                yield f"data: {json.dumps({'token': event['token']})}\n\n"
            elif etype == "error":
                yield f"data: {json.dumps({'error': event.get('error'), 'error_reason': event.get('error_reason'), 'provider': event.get('provider')})}\n\n"
                yield "data: [DONE]\n\n"
                return
            elif etype == "done":
                text = (event.get("text") or "").strip()
                if text:
                    _save_chat_message(cid, "assistant", text, used_model)
                yield "data: [DONE]\n\n"
                return

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
            "Content-Type": "text/event-stream; charset=utf-8",
        },
    )


@app.post("/api/agent/mcp-chat")
async def mcp_chat(req: MCPChatRequest, request: Request):
    if req.mode not in {"auto", "expert"}:
        raise HTTPException(status_code=422, detail="Choose Auto or Expert mode.")
    ai_rate_limiter.check(client_rate_key(request))
    user_id = resolve_client_id(request)
    conversation_id, db_history = _ensure_conversation(user_id, req.conversation_id, req.message, req.model or "")
    history = [
        {"role": entry.get("role"), "content": str(entry.get("content", ""))[:MAX_MESSAGE_CHARS]}
        for entry in req.history[-20:]
        if isinstance(entry, dict) and entry.get("role") in {"user", "assistant"}
    ] or db_history
    _save_chat_message(conversation_id, "user", req.message, req.model or "")

    result = await run_agent_with_mcp(
        req.message,
        req.model,
        history,
        req.system_prompt,
        req.mode,
        provider=req.provider,
        allow_fallback=req.allow_fallback,
    )
    if result.get("error"):
        raise HTTPException(status_code=int(result.get("status_code") or 503), detail=result["error"])
    _save_chat_message(conversation_id, "assistant", result.get("response", ""), result.get("model", ""))
    result["conversation_id"] = conversation_id
    return result

@app.get("/api/agents/status")
async def agent_status():
    (hybrid_status, starvector_status) = await asyncio.gather(
        ai_router.status(),
        _starvector_status(),
    )
    ollama_info = hybrid_status["providers"]["ollama"]
    cloud_info = hybrid_status["providers"]["cloudflare"]
    online = bool(ollama_info["available"])
    model_names = set(ollama_info.get("models") or [])
    return {
        "ollama": {"online": online, "models": ollama_info.get("models", []), "default_model": ollama_info.get("default_model", "")},
        "cloudflare": cloud_info,
        "providers": hybrid_status["providers"],
        "default_provider": hybrid_status["default_provider"],
        "active_provider": hybrid_status["active_provider"],
        "llama32": {"available": "llama3.2:3b" in model_names, "model": "llama3.2:3b"},
        "gemini": {"configured": bool(os.getenv("GEMINI_API_KEY"))},
        "huggingface": {"configured": bool(os.getenv("HF_TOKEN"))},
        "whisper": {"available": bool(os.getenv("HF_TOKEN")), "model": WHISPER_MODEL},
        "sksi": {"available": bool(online or cloud_info["available"])},
        "starvector": starvector_status,
    }


async def _starvector_status() -> dict:
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(0.8, connect=0.4)) as client:
            responses = await asyncio.gather(
                client.get(f"{COMFYUI_BASE_URL}/object_info/{STARVECTOR_LOADER_NODE}"),
                client.get(f"{COMFYUI_BASE_URL}/object_info/{STARVECTOR_GENERATOR_NODE}"),
                client.get(f"{COMFYUI_BASE_URL}/object_info/{STARVECTOR_OUTPUT_NODE}"),
            )
        if any(response.status_code != 200 for response in responses):
            return {"online": False, "ready": False, "model": STARVECTOR_MODEL, "models": []}
        loader_info = responses[0].json().get(STARVECTOR_LOADER_NODE, {})
        model_field = loader_info.get("input", {}).get("required", {}).get("gguf_name", [[]])[0]
        models = model_field if isinstance(model_field, list) else []
        return {
            "online": True,
            "ready": STARVECTOR_MODEL in models,
            "model": STARVECTOR_MODEL,
            "models": models,
        }
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return {"online": False, "ready": False, "model": STARVECTOR_MODEL, "models": []}


@app.get("/api/starvector/status")
async def starvector_status():
    return await _starvector_status()


@app.post("/api/starvector/convert")
async def starvector_convert(image: UploadFile = File(...)):
    """Upload one image to ComfyUI and return the SVG generated by StarVector."""
    status = await _starvector_status()
    if not status["online"]:
        raise HTTPException(status_code=503, detail="The local image-to-SVG service is offline. Start ComfyUI with the StarVector extension first.")
    if STARVECTOR_MODEL not in status["models"]:
        available = ", ".join(status["models"]) or "none found"
        raise HTTPException(status_code=503, detail=f"The configured StarVector model is not installed. Expected {STARVECTOR_MODEL}; available: {available}.")

    extension = Path(image.filename or "image").suffix.lower()
    if extension not in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}:
        raise HTTPException(status_code=415, detail="Choose a PNG, JPEG, WebP, or BMP image.")
    image_bytes = await image.read(STARVECTOR_MAX_IMAGE_BYTES + 1)
    if not image_bytes:
        raise HTTPException(status_code=400, detail="The selected image is empty.")
    if len(image_bytes) > STARVECTOR_MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="Images must be 12 MB or smaller.")
    try:
        with Image.open(BytesIO(image_bytes)) as uploaded_image:
            uploaded_image.verify()
            if uploaded_image.format not in {"PNG", "JPEG", "WEBP", "BMP"}:
                raise HTTPException(status_code=415, detail="Choose a PNG, JPEG, WebP, or BMP image.")
    except (UnidentifiedImageError, OSError):
        raise HTTPException(status_code=400, detail="The uploaded file is not a readable image.")

    client_id = uuid.uuid4().hex
    safe_filename = f"carriercompass-{client_id}{extension}"
    workflow = {
        "1": {"class_type": "LoadImage", "inputs": {"image": safe_filename, "upload": "image"}},
        "2": {"class_type": STARVECTOR_LOADER_NODE, "inputs": {
            "gguf_name": STARVECTOR_MODEL, "device": "auto", "precision": "auto",
        }},
        "3": {"class_type": STARVECTOR_GENERATOR_NODE, "inputs": {
            "starvector": ["2", 0], "image": ["1", 0], "max_new_tokens": 4096,
            "temperature": 1.5, "top_p": 0.9, "num_beams": 2,
            "seed": 0, "loop_guard": True, "on_failure": "vtracer",
            "refine_steps": 100, "refine_paths": True,
        }},
        "4": {"class_type": STARVECTOR_OUTPUT_NODE, "inputs": {"svg": ["3", 0]}},
    }

    try:
        async with httpx.AsyncClient(
            timeout=httpx.Timeout(900.0, connect=8.0), follow_redirects=True
        ) as client:
            upload_response = await client.post(
                f"{COMFYUI_BASE_URL}/upload/image",
                data={"type": "input", "overwrite": "true"},
                files={"image": (safe_filename, image_bytes, image.content_type or "application/octet-stream")},
            )
            upload_response.raise_for_status()
            uploaded = upload_response.json()
            workflow["1"]["inputs"]["image"] = "/".join(
                part for part in (uploaded.get("subfolder", ""), uploaded.get("name", safe_filename)) if part
            )
            queued = await client.post(
                f"{COMFYUI_BASE_URL}/prompt", json={"prompt": workflow, "client_id": client_id}
            )
            queued.raise_for_status()
            prompt_id = queued.json().get("prompt_id")
            if not prompt_id:
                raise HTTPException(status_code=502, detail="ComfyUI did not return a workflow ID.")
            deadline = asyncio.get_running_loop().time() + 840.0
            while asyncio.get_running_loop().time() < deadline:
                await asyncio.sleep(1.0)
                history_response = await client.get(f"{COMFYUI_BASE_URL}/history/{prompt_id}")
                history_response.raise_for_status()
                entry = history_response.json().get(prompt_id)
                if not entry:
                    continue
                status_info = entry.get("status", {})
                if status_info.get("status_str") == "error":
                    raise HTTPException(status_code=502, detail="StarVector could not convert this image. Check the ComfyUI log for details.")
                output = entry.get("outputs", {}).get("4", {})
                documents = output.get("svg") or output.get("text")
                if documents:
                    svg = documents[0] if isinstance(documents, list) else documents
                    if isinstance(svg, dict):
                        svg = svg.get("svg") or svg.get("text")
                    if isinstance(svg, str) and "<svg" in svg[:1000].lower():
                        return {"svg": svg, "filename": image.filename or "image", "model": STARVECTOR_MODEL}
                if status_info.get("completed"):
                    raise HTTPException(status_code=502, detail="StarVector finished without returning SVG markup.")
            raise HTTPException(status_code=504, detail="StarVector conversion took too long. Check the ComfyUI queue and try again.")
    except HTTPException:
        raise
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=502, detail=f"The local image-to-SVG service could not complete the request ({type(exc).__name__}).") from exc


@app.post("/api/agents/transcribe")
async def transcribe_audio(audio: UploadFile = File(...)):
    """Transcribe uploaded audio with Hugging Face's Whisper large-v3 endpoint."""
    token = os.getenv("HF_TOKEN")
    if not token:
        raise HTTPException(status_code=503, detail="Whisper needs an HF_TOKEN with Inference Providers access in the backend environment.")

    extension = Path(audio.filename or "audio").suffix.lower()
    allowed_extensions = {".wav", ".mp3", ".m4a", ".mp4", ".mpeg", ".mpga", ".webm", ".ogg", ".flac", ".aac"}
    if extension not in allowed_extensions:
        raise HTTPException(status_code=415, detail="Choose a WAV, MP3, M4A, MP4, WebM, OGG, FLAC, or AAC audio file.")
    audio_bytes = await audio.read(WHISPER_MAX_AUDIO_BYTES + 1)
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="The selected audio file is empty.")
    if len(audio_bytes) > WHISPER_MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Audio files must be 25 MB or smaller.")

    content_type = audio.content_type or "application/octet-stream"
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(300.0, connect=10.0)) as client:
            response = await client.post(
                f"https://router.huggingface.co/hf-inference/models/{WHISPER_MODEL}",
                headers={"Authorization": f"Bearer {token}", "Content-Type": content_type},
                content=audio_bytes,
            )
        if response.status_code in {401, 403}:
            raise HTTPException(status_code=503, detail="The Hugging Face token needs Inference Providers permission to use Whisper.")
        if response.status_code == 503:
            raise HTTPException(status_code=503, detail="Whisper is loading or temporarily unavailable. Please try again shortly.")
        if response.is_error:
            raise HTTPException(status_code=502, detail="Hugging Face could not transcribe this audio. Check the audio format and try again.")
        result = response.json()
        transcript = result.get("text", "") if isinstance(result, dict) else ""
        if not transcript.strip():
            raise HTTPException(status_code=502, detail="Whisper returned an empty transcription.")
        return {"text": transcript, "model": WHISPER_MODEL, "filename": audio.filename or "audio"}
    except HTTPException:
        raise
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(status_code=502, detail=f"Whisper transcription failed ({type(exc).__name__}).") from exc

@app.post("/api/agents/chat")
async def external_agent_chat(req: AgentChatRequest):
    """Server-side provider calls keep third-party API keys out of the browser."""
    clock_answer = deterministic_time_answer(req.prompt)
    if clock_answer:
        return {"text": clock_answer}
    system_prompt = add_clock_context(req.system_prompt)
    if req.provider == "gemini":
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise HTTPException(status_code=503, detail="Gemini is not connected. Set GEMINI_API_KEY in the backend environment and restart FastAPI.")
        model = req.model or os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
        payload = {"contents": [{"role": "user", "parts": [{"text": req.prompt}]}],
                   "generationConfig": {"temperature": 0.7}}
        payload["systemInstruction"] = {"parts": [{"text": system_prompt}]}
        async with httpx.AsyncClient(timeout=90.0) as client:
            response = await client.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                         headers={"x-goog-api-key": api_key}, json=payload)
        if response.is_error:
            raise HTTPException(status_code=502, detail="Your assistant is temporarily unavailable. Please try again shortly.")
        data = response.json()
        text = "".join(part.get("text", "") for part in data.get("candidates", [{}])[0].get("content", {}).get("parts", []))
        return {"text": text}
    if req.provider == "huggingface":
        token = os.getenv("HF_TOKEN")
        if not token:
            raise HTTPException(status_code=503, detail="Hugging Face is not connected. Set HF_TOKEN in the backend environment and restart FastAPI.")
        model = req.model or os.getenv("HF_MODEL", "Qwen/Qwen3-4B-Instruct-2507")
        messages = []
        messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": req.prompt})
        async with httpx.AsyncClient(timeout=90.0) as client:
            response = await client.post("https://router.huggingface.co/v1/chat/completions",
                headers={"Authorization": f"Bearer {token}"}, json={"model": model, "messages": messages, "stream": False})
        if response.is_error:
            raise HTTPException(status_code=502, detail="Your assistant is temporarily unavailable. Please try again shortly.")
        data = response.json()
        return {"text": data.get("choices", [{}])[0].get("message", {}).get("content", "")}
    raise HTTPException(status_code=400, detail="Unsupported external provider")

@app.post("/api/telemetry/care-check")
def record_care_check(req: CareCheckRequest):
    """Record coarse care signals without collecting mouse coordinates."""
    score = 4 if req.event in {"client_error", "idle_3m"} else 1
    log_id = f"care_{uuid.uuid4().hex[:12]}"
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO care_logs (id, student_id, event, route, score, occurred_at) VALUES (?, ?, ?, ?, ?, ?)",
            (log_id, req.student_id, req.event, req.route, score, req.occurred_at or datetime.now(timezone.utc).isoformat()),
        )
        conn.commit()
    return {"status": "recorded", "id": log_id, "score": score}

@app.get("/api/telemetry/care-logs")
def list_care_logs(min_score: int = 3):
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT id, student_id, event, route, score, occurred_at FROM care_logs WHERE score >= ? ORDER BY occurred_at DESC LIMIT 30",
            (min_score,),
        ).fetchall()
    return {"logs": [dict(row) for row in rows]}

@app.post("/api/telemetry/intervene")
def record_intervention(req: CareInterventionRequest):
    created_at = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO care_interventions (id, care_log_id, note, created_at) VALUES (?, ?, ?, ?)",
            (f"int_{uuid.uuid4().hex[:12]}", req.care_log_id, req.note, created_at),
        )
        conn.commit()
    return {"status": "intervention_recorded", "created_at": created_at}

@app.post("/api/roadmaps/progress")
def save_roadmap_progress(req: RoadmapProgressRequest):
    updated_at = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO roadmap_progress (id, student_id, milestone_id, note, updated_at) VALUES (?, ?, ?, ?, ?) "
            "ON CONFLICT(student_id, milestone_id) DO UPDATE SET note=excluded.note, updated_at=excluded.updated_at",
            (f"road_{uuid.uuid4().hex[:12]}", req.student_id, req.milestone_id, req.note, updated_at),
        )
        conn.commit()
    return {"status": "saved", "milestone_id": req.milestone_id, "updated_at": updated_at}

# -----------------------------------------------------------------------------
# Core Status & Models Endpoints
# -----------------------------------------------------------------------------
@app.get("/")
def read_root():
    return {
        "status": "online",
        "engine": "AI assistant",
        "persistence": "SQLite Active",
    }

@app.get("/api/models")
async def list_models():
    """Report local assistant availability without exposing implementation names."""
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(f"{OLLAMA_BASE_URL}/api/tags")
            if resp.status_code == 200:
                return {"available": bool(resp.json().get("models"))}
    except Exception:
        pass
    return {"available": False}

# -----------------------------------------------------------------------------
# SQLite Conversation & History Persistence Endpoints
# -----------------------------------------------------------------------------
@app.get("/api/conversations")
def list_conversations(request: Request):
    """List saved conversations scoped to the caller's client/user ID."""
    user_id = resolve_client_id(request)
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.cursor()
        cur.execute(
            "SELECT id, title, created_at, updated_at FROM conversations WHERE user_id = ? ORDER BY updated_at DESC",
            (user_id,),
        )
        rows = cur.fetchall()
        return {"conversations": [dict(r) for r in rows]}

@app.post("/api/conversations")
def create_conversation(req: CreateConversationRequest, request: Request):
    """Create a new conversation session."""
    user_id = resolve_client_id(request)
    cid = f"conv_{uuid.uuid4().hex[:12]}"
    now = datetime.now(timezone.utc).isoformat()
    title = req.title.strip() if req.title and req.title.strip() else "New Career Discussion"

    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO conversations (id, user_id, title, model, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (cid, user_id, title, "", now, now),
        )
        conn.commit()

    return {"id": cid, "title": title, "created_at": now, "updated_at": now}

@app.get("/api/conversations/{conversation_id}/messages")
def get_conversation_messages(conversation_id: str, request: Request):
    """Fetch all chronological messages in a conversation owned by the caller."""
    user_id = resolve_client_id(request)
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        owner = conn.execute(
            "SELECT user_id FROM conversations WHERE id = ?",
            (conversation_id,),
        ).fetchone()
        if not owner or (owner["user_id"] or "demo-student") != user_id:
            raise HTTPException(status_code=404, detail="Conversation not found")
        cur = conn.cursor()
        cur.execute(
            "SELECT id, conversation_id, role, content, created_at FROM messages WHERE conversation_id = ? ORDER BY created_at ASC",
            (conversation_id,),
        )
        rows = cur.fetchall()
        return {"messages": [dict(r) for r in rows]}

@app.delete("/api/conversations/{conversation_id}")
def delete_conversation(conversation_id: str, request: Request):
    """Delete a conversation and all its associated messages owned by the caller."""
    user_id = resolve_client_id(request)
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        owner = conn.execute("SELECT user_id FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
        if not owner or (owner["user_id"] or "demo-student") != user_id:
            raise HTTPException(status_code=404, detail="Conversation not found")
        conn.execute("DELETE FROM messages WHERE conversation_id = ?", (conversation_id,))
        conn.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
        conn.commit()
    return {"status": "deleted", "id": conversation_id}

# -----------------------------------------------------------------------------
# Real-time Streaming Chat Endpoint with SQLite Persistence
# -----------------------------------------------------------------------------
@app.post("/api/chat")
async def chat_endpoint(req: ChatRequest, request: Request):
    ai_rate_limiter.check(client_rate_key(request))
    user_id = resolve_client_id(request)
    clock_answer = deterministic_time_answer(req.prompt)
    now_iso = datetime.now(timezone.utc).isoformat()
    async with httpx.AsyncClient(timeout=4.0) as discovery_client:
        model_candidates = await ranked_ollama_models(discovery_client, OLLAMA_BASE_URL)
    initial_model = model_candidates[0] if model_candidates else ""

    # Resolve or create conversation scoped to caller
    cid, _ = _ensure_conversation(user_id, req.conversation_id, req.prompt, initial_model)
    _save_chat_message(cid, "user", req.prompt, initial_model)

    async def generate():
        # First send session metadata frame so frontend has conversation ID
        yield f"data: {json.dumps({'conversation_id': cid})}\n\n"

        assistant_content = []
        selected_model = initial_model
        timeout = httpx.Timeout(connect=5.0, read=None, write=10.0, pool=5.0)

        # Build multi-turn message list for Ollama /api/chat
        # Load last N messages from DB for rolling context (keeps within num_ctx)
        MAX_HISTORY_TURNS = 10  # last 10 user+assistant turns = 20 messages max
        context_messages = []
        with sqlite3.connect(DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            cur = conn.cursor()
            cur.execute(
                "SELECT role, content FROM messages WHERE conversation_id = ? ORDER BY created_at ASC",
                (cid,)
            )
            db_msgs = cur.fetchall()
            # Take last MAX_HISTORY_TURNS * 2 messages (user+assistant pairs)
            for row in db_msgs[-(MAX_HISTORY_TURNS * 2):]:
                context_messages.append({"role": row["role"], "content": row["content"]})

        # If client sent explicit history override use it, otherwise use DB history
        if req.history:
            context_messages = [{"role": m.role, "content": m.content} for m in req.history]

        # Append current user turn to the context
        context_messages.insert(0, {"role": "system", "content": add_clock_context(req.system_prompt)})
        context_messages.append({"role": "user", "content": req.prompt})

        if clock_answer:
            assistant_content.append(clock_answer)
            yield f"data: {json.dumps({'token': clock_answer})}\n\n"

        async with httpx.AsyncClient(timeout=timeout) as client:
            if not model_candidates:
                if not clock_answer:
                    yield f"data: {json.dumps({'error': 'Your assistant is temporarily unavailable. Please try again shortly.'})}\n\n"
            else:
                for candidate in ([] if clock_answer else model_candidates):
                    attempt_content = []
                    attempt_error = None
                    completed = False
                    try:
                        payload = {
                            "model": candidate,
                            "messages": context_messages,
                            "stream": True,
                            "keep_alive": -1,
                            "options": {"num_ctx": 4096, "temperature": 0.7},
                        }
                        async with client.stream("POST", f"{OLLAMA_BASE_URL}/api/chat", json=payload) as response:
                            if response.status_code != 200:
                                await response.aread()
                                continue
                            async for line in response.aiter_lines():
                                if not line:
                                    continue
                                try:
                                    data = json.loads(line)
                                except json.JSONDecodeError:
                                    continue
                                if data.get("error"):
                                    attempt_error = data["error"]
                                    break
                                token = data.get("message", {}).get("content", "")
                                if token:
                                    attempt_content.append(token)
                                    assistant_content.append(token)
                                    yield f"data: {json.dumps({'token': token})}\n\n"
                                if data.get("done", False):
                                    completed = True
                                    break
                    except httpx.ConnectError:
                        attempt_error = "offline"
                    except Exception:
                        attempt_error = "failed"

                    if attempt_content or completed:
                        selected_model = candidate
                        break
                    if attempt_error == "offline":
                        break

                if not assistant_content:
                    yield f"data: {json.dumps({'error': 'Your assistant is temporarily unavailable. Please try again shortly.'})}\n\n"

        # Save assistant message into SQLite once stream completes
        final_text = "".join(assistant_content).strip()
        if final_text:
            done_iso = datetime.now(timezone.utc).isoformat()
            asst_msg_id = f"msg_{uuid.uuid4().hex[:12]}"
            with sqlite3.connect(DB_PATH) as conn:
                conn.execute(
                    "INSERT INTO messages (id, conversation_id, role, content, model, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                    (asst_msg_id, cid, "assistant", final_text, selected_model, done_iso),
                )
                conn.execute(
                    "UPDATE conversations SET updated_at = ?, model = ? WHERE id = ?",
                    (done_iso, selected_model, cid),
                )
                conn.commit()

        yield "data: [DONE]\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
            "Content-Type": "text/event-stream; charset=utf-8",
        },
    )
