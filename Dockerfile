# ── Stage 1: build React frontend ────────────────────────────────────────────
FROM node:22-slim AS web-builder
WORKDIR /web
COPY web/package*.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

# ── Stage 2: Python backend ───────────────────────────────────────────────────
FROM python:3.13-slim

WORKDIR /app

# System deps for sentence-transformers / torch CPU build
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r requirements.txt

# Copy source
COPY app/ ./app/
COPY data/demo/ ./data/demo/
COPY evals/ ./evals/

# Copy built frontend — FastAPI serves this as static files in production
COPY --from=web-builder /web/dist ./web/dist

# Pre-ingest demo corpus at build time so the container starts ready.
# Summaries are skipped here (no GROQ_API_KEY at build time) and generated
# on first query at runtime instead.
ENV HF_HUB_DISABLE_SYMLINKS_WARNING=1

RUN cd app && python ingest.py ../data/demo

EXPOSE 8000

# api.py is inside /app/app/ — run as a module from /app
WORKDIR /app/app
CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8000"]
