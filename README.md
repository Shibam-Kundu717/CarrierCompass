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
CARRIER_COMPASS2/
├── backend/
│   ├── main.py              # FastAPI app, lifespan MCP startup, chat, telemetry & media routes
│   ├── feature_api.py       # SQLAlchemy models & routes for communities, goals, roadmaps, habits & analytics
│   ├── mcp_bridge.py        # Ollama tool-calling orchestrator, live web evidence & Playwright/YouTube MCP
│   ├── ollama_models.py     # Local Ollama model discovery, ranking & retry policy
│   ├── time_service.py      # Deterministic local clock & time-query helper
│   ├── youtube_stdio.py     # Local Python stdio MCP server for YouTube search & captions
│   └── requirements.txt     # Python dependencies (Python 3.12 recommended)
├── frontend/
│   ├── src/
│   │   ├── App.jsx
│   │   └── components/
│   │       ├── Workspace.jsx          # Main shell, theme toggle, dashboard & profile modal
│   │       ├── GoalRoadmaps.jsx       # Multi-goal creation & milestone checklists
│   │       ├── CommunityHub.jsx       # Public/private groups, feed, replies & QR invites
│   │       ├── AgentStudio.jsx        # Unified AI chat, Ask SKSI, Image-to-SVG & Whisper UI
│   │       ├── HabitTracker.jsx       # Monthly/weekly worksheet & streak tracker
│   │       ├── ProgressAnalytics.jsx  # Recharts 30-day analytics & adaptive nudges
│   │       └── Scene.jsx              # Three.js / React Three Fiber visual scene
│   ├── vite.config.js       # Vite dev server & same-origin /api proxy
│   └── package.json
├── docs/
│   └── screenshots/         # UI screenshots used in documentation
├── PROJECT_PROGRESS.txt     # Chronological development & verification log
└── skills.txt               # Agent skill acquisition instructions
```

---

## Getting Started

### Prerequisites
- **Node.js** 20+ (verified with Node `v24.22.0` / `npm` `12.2.2`)
- **Python 3.12** (recommended for prebuilt Windows wheels matching `backend/requirements.txt`)
- **Ollama** running locally on `http://localhost:11434` (for local AI chat & roadmap generation)

### 1. Backend Setup (FastAPI)

```powershell
cd backend
py -3.12 -m venv ..\.venv312
..\.venv312\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn main:app --host 127.0.0.1 --port 8000
```

The API server starts on `http://127.0.0.1:8000` (interactive docs at `http://127.0.0.1:8000/docs`).

### 2. Frontend Setup (Vite + React)

In a separate terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open **`http://localhost:5173`** in your browser. Vite proxies `/api/*` requests to `http://127.0.0.1:8000` by default (configurable via `VITE_BACKEND_URL` in `frontend/.env.local`).

### Optional Environment Variables (No API Keys Needed by Default)

CarrierCompass runs out-of-the-box with **zero API keys**. The optional variables below are only needed if you want to customize local endpoints or opt into external cloud providers:

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Local or remote Ollama server URL |
| `OLLAMA_MODEL_PREFERENCE` | *(built-in 8B ranking)* | Comma-separated model preference override |
| `DATABASE_URL` | `sqlite:///backend/carrier_features.db` | SQLAlchemy connection string (e.g. `mysql+pymysql://...`) |
| `GEMINI_API_KEY` | *(unset)* | Enables server-side Gemini calls |
| `HF_TOKEN` | *(unset)* | Enables Hugging Face Inference & Whisper Large-v3 transcription |
| `COMFYUI_BASE_URL` | `http://127.0.0.1:8188` | Enables local StarVector Image-to-SVG workflow |
| `VITE_BACKEND_URL` | `http://127.0.0.1:8000` | Target backend URL for the Vite dev proxy |

---

## API Surface

| Area | Key Endpoints |
| :--- | :--- |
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
