<div align="center">

# 🧭 CarrierCompass

**A local-first AI career workspace, goal roadmap planner, habit tracker, and peer community platform.**

> 🚀 **Active Development:** Currently working on **Carrier Compass 3**!

[![React](https://img.shields.io/badge/Frontend-React%2018%20%2B%20Vite%206-19724c?style=flat-square&logo=react)](https://react.dev/)
[![FastAPI](https://img.shields.io/badge/Backend-FastAPI%20%2B%20SQLAlchemy-0c4c35?style=flat-square&logo=fastapi)](https://fastapi.tiangolo.com/)
[![Ollama](https://img.shields.io/badge/Local%20AI-Ollama%20%2B%20MCP-238258?style=flat-square)](https://ollama.com/)
[![Live Demo on Vercel](https://img.shields.io/badge/Live%20Demo-Vercel-000000?style=flat-square&logo=vercel)](https://carriercompass-iota.vercel.app)
[![GitHub Pages](https://img.shields.io/badge/GitHub%20Pages-Site-176e49?style=flat-square&logo=github)](https://shibam-kundu717.github.io/CarrierCompass/)
[![Postman](https://img.shields.io/badge/API%20Collection-Postman-FF6C37?style=flat-square&logo=postman)](https://github.com/Shibam-Kundu717/CarrierCompass/blob/main/docs/postman/CarrierCompass.postman_collection.json)
[![API Key](https://img.shields.io/badge/API%20Keys-None%20Required%20(100%25%20Local)-19724c?style=flat-square)](#zero-api-keys--unlimited-usage)

[Overview](#overview) • [Published Links](#published-links) • [Zero API Keys & Unlimited Usage](#zero-api-keys--unlimited-usage) • [AI Accuracy & Reliability](#ai-accuracy--reliability) • [Screenshots](#screenshots) • [Key Features](#key-features) • [Architecture](#architecture) • [Getting Started](#getting-started) • [API Surface](#api-surface)

</div>

---

## Overview

**CarrierCompass** brings personal career planning, daily execution, peer learning communities, and privacy-respecting AI assistance into one cohesive workspace. **No external API keys are used** for the core platform: all AI chat, career guidance, roadmap generation, and live web research run locally through **Ollama**, **FastAPI**, and **MCP (Model Context Protocol)**, giving you **unlimited usage** with zero cloud API bills or rate limits.

---

## Published Links

| Platform | Resource | Link |
| :--- | :--- | :--- |
| **Live App (Vercel)** | Production Frontend Deployment | https://carriercompass-iota.vercel.app |
| **GitHub** | Source Repository (`main`) | https://github.com/Shibam-Kundu717/CarrierCompass |
| **GitHub Pages** | Static Pages Mirror *(queued via Actions)* | https://shibam-kundu717.github.io/CarrierCompass/ |
| **Vercel Clone** | One-Click Deploy (`vercel.json` preconfigured) | [Deploy to Vercel](https://vercel.com/new/clone?repository-url=https://github.com/Shibam-Kundu717/CarrierCompass) |
| **Postman** | API Collection (v2.1 JSON) | [CarrierCompass.postman_collection.json](docs/postman/CarrierCompass.postman_collection.json) · [Import via Raw URL](https://raw.githubusercontent.com/Shibam-Kundu717/CarrierCompass/main/docs/postman/CarrierCompass.postman_collection.json) |
| **Postman** | Local Environment JSON | [CarrierCompass.postman_environment.json](docs/postman/CarrierCompass.postman_environment.json) |
| **LinkedIn** | Project Launch Post | https://www.linkedin.com/feed/update/urn:li:activity:7542906755698016256/ |

> 💡 **Note on Static Hosting (GitHub Pages / Vercel):** The React frontend builds and runs on static hosts, while full local AI chat (`Ollama`), live web MCP research, and SQLite persistence run when paired with the FastAPI backend (`uvicorn main:app --port 8000` or a configured `VITE_API_URL`).

---

## Zero API Keys & Unlimited Usage

- **No API Keys Required:** The website runs **without any commercial LLM API key** (`OPENAI_API_KEY`, `GEMINI_API_KEY`, etc. are **not** required or used by the default platform).
- **Unlimited AI Conversations & Roadmaps:** Because inference executes locally on your machine through **Ollama** (`http://localhost:11434`), there are **no per-token fees, no daily message quotas, and no cloud throttling**—you can chat, regenerate roadmaps, and run research queries unlimited times.
- **Zero-Key Live Web & YouTube MCP Tools:** Live web search (`Bing` RSS + direct page retrieval + isolated `Playwright` browser MCP) and YouTube search/caption retrieval (`youtube_stdio.py`) work without paid search or YouTube API keys.
- **Private by Default:** Conversation threads (`chat_history.db`) and user records (`carrier_features.db`) stay on your local machine.

---

## AI Accuracy & Reliability

Rather than trusting single-pass model memory, `CarrierCompass AI` enforces a multi-layer accuracy pipeline in [`backend/mcp_bridge.py`](backend/mcp_bridge.py), [`backend/ollama_models.py`](backend/ollama_models.py), and [`backend/time_service.py`](backend/time_service.py):

1. **Evidence-Validated Live Web Grounding (`_validate_live_evidence`)**
   - Time-sensitive, news, market-price, and recommendation queries automatically fetch live web search results and extract readable page text before generating an answer.
   - If no readable live source page can be verified, the agent refuses to guess and informs the user instead of hallucinating stale data.
   - Retrieved responses cite clickable Markdown source URLs and distinguish actual article publication dates from search-feed index dates.
2. **Expert Mode & Dual-Model Accuracy Review**
   - In **Expert** mode—or automatically on complex analytical queries (`compare`, `review`, `audit`, `debug`, `verify`, etc.)—a second distinct local model performs an independent, low-temperature (`temperature: 0.2`) verification pass over the draft answer to catch factual slips, missing caveats, and unsupported claims.
3. **Deterministic Clock & Low-Temperature Generation**
   - Date and time questions are answered deterministically from the local system clock (`deterministic_time_answer`), never guessed by an LLM.
   - Primary agent synthesis runs at conservative temperature (`0.3`) with up to 8 bounded tool-calling steps and automatic retry if a model outputs a search narration instead of the final answer.
4. **Automatic Model Ranking & Resilient Fallback**
   - [`ollama_models.py`](backend/ollama_models.py) discovers installed local Ollama models (capped at the 8B parameter tier, prioritizing `qwen3:8b`, `gemma4:e4b`, `qwen2.5vl:7b`, `qwen2.5:7b`, and `deepseek-coder:6.7b`), routes compact models (`llama3.2:3b`, `qwen2.5:3b`, `phi3:mini`) for fast live-evidence summarization, and retries alternate eligible models if a model fails.

---

## Screenshots

### 1. Workspace Dashboard (Day & Night Themes)
At-a-glance overview of active goals, habit consistency, AI assistant readiness, streaks, and quick navigation—complete with a persistent Day / Night theme toggle.

| Day Mode | Night Mode |
| :---: | :---: |
| ![CarrierCompass Dashboard Day Mode](docs/screenshots/01-dashboard.png) | ![CarrierCompass Dashboard Night Mode](docs/screenshots/07-dashboard-dark.png) |

---

### 2. Multi-Goal AI Roadmaps
Set multiple career targets with career tracks and target dates, generate chronological milestone roadmaps via local AI, and track completion step by step.

![Goal Roadmaps](docs/screenshots/02-roadmaps.png)

---

### 3. Communities & Study Circles
Discover public communities or request access to private groups, share text/photo posts with nested replies and upvotes, and connect instantly via personal and group QR codes.

![Communities Hub](docs/screenshots/03-communities.png)

---

### 4. AI Agents Studio (CarrierCompass AI, MCP & Specialist Tools)
Unified **CarrierCompass AI** chat (`Auto` and `Expert` review modes) backed by local Ollama routing, live web research via MCP (`Playwright` / direct web retrieval + `YouTube` stdio MCP), **Ask SKSI** career guidance, **Image to SVG** (`ComfyUI` / `StarVector`), and **Whisper Large-v3** audio transcription.

![AI Agents Studio](docs/screenshots/04-ai-agents.png)

---

### 5. Monthly & Weekly Habit Tracker
Spreadsheet-inspired monthly habit tracker featuring editable monthly affirmations, weekly progress rings, ranked habit completion bars, and daily/weekly check-ins persisted to the backend.

![Habit Tracker](docs/screenshots/05-habit-tracker.png)

---

### 6. Progress Analytics
Interactive **Recharts** 30-day learning rhythm visualization combining habit check-ins, completed milestones, active streaks, community membership, and actionable next-step nudges.

![Progress Analytics](docs/screenshots/06-progress-analytics.png)

---

## Key Features

- **Unified Student Workspace (`Workspace.jsx`)**
  - Responsive sidebar navigation across **Dashboard**, **My Learning**, **Roadmaps**, **Communities**, **AI Agents**, **Habit Tracker**, and **Progress Analytics**.
  - Editable student profile modal (display name, profile photo upload, goals, skills) with personal QR code generation (`qrcode.react`) and camera QR scanning (`html5-qrcode`).
  - Day and Night themes persisted in `localStorage`.

- **Local-First AI & MCP Orchestration (`mcp_bridge.py`, `ollama_models.py`)**
  - Automatic discovery and size-aware ranking of installed local Ollama models (capped at the 8B tier by default, prioritizing `qwen3:8b`, `qwen2.5:7b`, and compact fallbacks).
  - **Auto & Expert modes** with bounded second-model review and persistent SQLite conversation threads (`chat_history.db`).
  - **Grounded Live Research**: Detects time-sensitive or recommendation queries, fetches live web evidence with source validation, and returns clickable Markdown source citations.
  - **MCP Integrations**: Playwright browser MCP (`npx playwright-mcp`) and Python stdio YouTube search/transcript server (`youtube_stdio.py`).
  - **Optional Specialist Pipelines**: Local `ComfyUI` + `StarVector` image-to-SVG conversion, `Whisper Large-v3` audio transcription (via server-side `HF_TOKEN`), and optional Gemini / Hugging Face endpoints.

- **Persistent Goals, Habits & Communities (`feature_api.py`)**
  - SQLAlchemy data layer defaulting to local SQLite (`carrier_features.db`) with drop-in `DATABASE_URL` support for MySQL (`PyMySQL`).
  - Public instant-join and private admin-approved communities, threaded posts with image support, upvotes, sorting, and member directories.
  - Multi-goal tracking with persistent milestone toggling and 366-day habit check-in analytics.

---

## Architecture

```text
                        ┌────────────────────────────────────┐
                        │  Vercel Frontend (React + Vite 6)  │
                        │  https://carriercompass-iota...    │
                        └─────────────────┬──────────────────┘
                                          │ HTTPS / SSE (/api/ai/chat, /api/*)
                                          ▼
                        ┌────────────────────────────────────┐
                        │     FastAPI Backend & AI Router    │
                        │  (HF Spaces Docker or Local :8000) │
                        ├──────────────────┬─────────────────┤
                        │  Provider A:     │  Provider B:    │
                        │  Cloudflare      │  Local Ollama   │
                        │  Workers AI      │  (Qwen3:8B GPU) │
                        │  (Public Users)  │  (Private PC)   │
                        ├──────────────────┴─────────────────┤
                        │  MCP & Grounding Layer             │
                        │  Bing RSS · YouTube stdio · Clock  │
                        │  Playwright Chrome MCP (Local only)│
                        ├────────────────────────────────────┤
                        │  SQLite (local) / PostgreSQL (cloud)│
                        └────────────────────────────────────┘
```

```text
CARRIER_COMPASS2/
├── backend/
│   ├── providers/
│   │   ├── base.py                 # Provider interface, health & normalized error types
│   │   ├── cloudflare_provider.py  # Cloudflare Workers AI REST + SSE streaming adapter
│   │   └── ollama_provider.py      # Local Ollama adapter (<=8B VRAM policy & streaming)
│   ├── services/
│   │   └── ai_router.py            # Explicit Cloud AI <-> Local Ollama routing & health
│   ├── tests/
│   │   └── test_hybrid_ai.py       # Pytest suite (providers, routing, MCP SSRF, isolation)
│   ├── main.py                     # FastAPI app, /api/ai/*, MCP chat, telemetry & media
│   ├── feature_api.py              # SQLAlchemy communities, goals, roadmaps, habits & analytics
│   ├── mcp_bridge.py               # Hybrid MCP & live-evidence orchestration
│   ├── security.py                 # CORS policy, rate limiter, client isolation & tool checks
│   ├── ollama_models.py            # Local Ollama model discovery & ranking
│   ├── time_service.py             # Deterministic local clock & time-query helper
│   ├── youtube_stdio.py            # No-key YouTube search & captions MCP server
│   ├── Dockerfile                  # Hugging Face Spaces / Docker production container (port 7860)
│   ├── .env.example                # Backend environment template (no secrets committed)
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── api.js                  # Hybrid API resolver, SSE streaming client & X-Client-Id
│   │   └── components/
│   │       ├── Workspace.jsx          # Main shell, theme toggle, dashboard & profile modal
│   │       ├── GoalRoadmaps.jsx       # Multi-goal creation & milestone checklists
│   │       ├── CommunityHub.jsx       # Public/private groups, feed, replies & QR invites
│   │       ├── AgentStudio.jsx        # Cloud AI / Local Ollama switcher, Ask SKSI, SVG & Whisper
│   │       ├── HabitTracker.jsx       # Monthly/weekly worksheet & streak tracker
│   │       ├── ProgressAnalytics.jsx  # Recharts 30-day analytics & adaptive nudges
│   │       └── Scene.jsx              # Three.js / React Three Fiber visual scene
│   ├── vite.config.js
│   └── package.json
├── docs/
│   ├── postman/                    # Postman Collection & Environment JSONs
│   └── screenshots/                # UI screenshots used in documentation
├── PROJECT_PROGRESS.txt            # Chronological development & verification log
└── skills.txt                      # Agent skill acquisition instructions
```

---

## Hybrid Cloud + Local AI Deployment

### Which Features Run Where?

| Capability | Public Cloud (Vercel + HF Spaces + Cloudflare) | Local Laptop (FastAPI + Ollama + Chrome) |
| :--- | :--- | :--- |
| **UI, Roadmaps, Habits, Communities, Analytics** | Works for any visitor | Works locally |
| **AI Chat & Ask SKSI (Streaming)** | **Cloudflare Workers AI** (no visitor API key or Ollama needed) | **Local Ollama (`qwen3:8b`)** or Cloud AI |
| **Live Web Search & YouTube Captions** | Backend Bing RSS + `youtube_stdio.py` + clock | Bing RSS + `youtube_stdio.py` + Playwright Chrome MCP |
| **Image-to-SVG (`StarVector`)** | Requires local ComfyUI | Works with local ComfyUI |
| **Persistence** | Ephemeral SQLite unless `DATABASE_URL` (PostgreSQL) is set | Persistent local SQLite (`chat_history.db`, `carrier_features.db`) |

### Backend Environment Configuration (`backend/.env`)

Copy [backend/.env.example](backend/.env.example) to `backend/.env` (never commit `.env`):

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `AI_DEFAULT_PROVIDER` | `cloudflare` | Default inference route (`cloudflare` or `ollama`) |
| `CLOUDFLARE_ACCOUNT_ID` | *(unset)* | Cloudflare Account ID for Workers AI |
| `CLOUDFLARE_API_TOKEN` | *(unset)* | Server-side Cloudflare Workers AI token (never exposed to browser) |
| `CLOUDFLARE_MODEL` | `@cf/meta/llama-3.1-8b-instruct-fast` | Default Cloudflare Workers AI model |
| `CLOUDFLARE_TIMEOUT_SECONDS` | `45` | Request timeout for Cloud AI |
| `OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Local private Ollama endpoint (never expose publicly) |
| `OLLAMA_DEFAULT_MODEL` | `qwen3:8b` | Preferred local Ollama model (`<=8B` policy) |
| `ENABLE_LOCAL_OLLAMA` | `true` | Set `false` in public cloud containers |
| `ENABLE_PLAYWRIGHT_MCP` | `true` | Set `false` in headless cloud containers without Chrome |
| `CORS_ORIGINS` | `localhost:5173, vercel.app, github.io` | Allowed frontend origins |
| `AI_RATE_LIMIT_PER_MINUTE` | `30` | Per-client sliding-window rate limit on AI endpoints |
| `DATABASE_URL` | `sqlite:///backend/carrier_features.db` | Optional PostgreSQL (`postgresql+psycopg://...`) or MySQL URL |
| `VITE_API_URL` | *(unset / proxy)* | Set in Vercel project env to your public FastAPI backend URL |

### Free-Tier Limits, Security & Troubleshooting

- **Cloudflare Workers AI Free Tier:** Includes **10,000 Neurons/day**. If exhausted, CarrierCompass surfaces a clear HTTP `429` quota message rather than silently failing or misleading users.
- **Hugging Face Spaces Free Docker Tier:** Uses `backend/Dockerfile` on port `7860`. Free Spaces sleep after inactivity (~48h) and take ~15–30s to wake; container disk is ephemeral, so configure a free managed PostgreSQL `DATABASE_URL` (e.g. Neon/Supabase) for durable public user data.
- **Security Hardening:** API keys remain server-side only; model-generated MCP tool calls undergo SSRF/argument validation (`backend/security.py`); AI routes enforce sliding-window rate limiting and `8,000`-char input caps; conversations are isolated per `X-Client-Id`.
- **Troubleshooting:** If Cloud AI shows *Not configured*, set `CLOUDFLARE_ACCOUNT_ID` and `CLOUDFLARE_API_TOKEN` on your backend host. If Local Ollama shows *Offline*, start Ollama (`ollama serve`) and ensure FastAPI is running on port `8000`.

---

## Getting Started

### Prerequisites
- **Node.js** 20+ (verified with Node `v24.22.0` / `npm` `12.2.2`)
- **Python 3.12** (recommended for prebuilt Windows wheels matching `backend/requirements.txt`)
- **Ollama** running locally on `http://localhost:11434` (for local GPU AI chat & roadmaps)

### 1. Backend Setup (FastAPI)

```powershell
cd backend
py -3.12 -m venv ..\.venv312
..\.venv312\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
uvicorn main:app --host 127.0.0.1 --port 8000
```

The API server starts on `http://127.0.0.1:8000` (interactive docs at `http://127.0.0.1:8000/docs`). Run automated tests with `pytest backend/tests/test_hybrid_ai.py -v`.

### 2. Frontend Setup (Vite + React)

In a separate terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open **`http://localhost:5173`** in your browser. Vite proxies `/api/*` requests to `http://127.0.0.1:8000` by default.

### 3. Production Deployment (Vercel + HF Spaces)

1. Deploy `backend/` to a Docker host such as Hugging Face Spaces (using `backend/Dockerfile`, exposing port `7860`) and configure `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN`, `AI_DEFAULT_PROVIDER=cloudflare`, `ENABLE_LOCAL_OLLAMA=false`, and `ENABLE_PLAYWRIGHT_MCP=false` in Space Secrets.
2. In Vercel (`carriercompass`), set `VITE_API_URL` to your Hugging Face Space URL and deploy (`vercel deploy . --prod --yes --project carriercompass --verify`).

---

## API Surface

| Area | Key Endpoints |
| :--- | :--- |
| **Hybrid AI & Routing** | `GET /api/ai/providers`, `GET /api/ai/status`, `POST /api/ai/chat` (SSE streaming & JSON) |
| **AI & Agents** | `POST /api/agent/mcp-chat`, `POST /api/chat`, `POST /api/agents/chat`, `GET /api/agents/status`, `GET /api/models` |
| **Media & Speech** | `GET /api/starvector/status`, `POST /api/starvector/convert`, `POST /api/agents/transcribe` |
| **Conversations** | `GET/POST /api/conversations`, `GET /api/conversations/{id}/messages`, `DELETE /api/conversations/{id}` |
| **Roadmaps & Goals** | `GET/POST /api/goals`, `GET /api/roadmaps`, `POST /api/roadmaps/generate`, `PATCH /api/roadmaps/milestones/{id}` |
| **Habits & Analytics** | `GET/POST /api/habits`, `PUT /api/habits/{id}/check`, `DELETE /api/habits/{id}`, `GET /api/analytics/progress` |
| **Communities & Profiles** | `GET/POST /api/communities/groups`, `GET/POST /api/communities/groups/{id}/messages`, `POST .../join`, `GET/PUT /api/profile/{user_id}`, `GET /api/profile/qr` |

---

## Development Notes

- **What's Next — Carrier Compass 3:** Currently actively working on **Carrier Compass 3** with next-generation workflows and expanded multi-agent capabilities.
- By default, the UI operates with the `demo-student` identity; add server-side authentication and authorization before exposing the application publicly.
- See [PROJECT_PROGRESS.txt](PROJECT_PROGRESS.txt) for detailed milestone history and environment notes.
