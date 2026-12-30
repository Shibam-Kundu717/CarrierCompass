FROM python:3.12-slim

WORKDIR /app

# Install system dependencies for Pillow / TLS / healthchecks
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Cloud container defaults: Cloudflare Workers AI primary, Playwright browser disabled
ENV HOST=0.0.0.0 \
    PORT=7860 \
    AI_DEFAULT_PROVIDER=cloudflare \
    ENABLE_LOCAL_OLLAMA=false \
    ENABLE_PLAYWRIGHT_MCP=false

EXPOSE 7860

CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-7860}"]
