# ── Stage 1: build React frontend ────────────────────────────────────────────
FROM node:20-slim AS web-builder
WORKDIR /web
COPY web/package*.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

# ── Stage 2: Python backend ───────────────────────────────────────────────────
FROM python:3.11-slim

WORKDIR /app

# System deps for sentence-transformers / torch
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy backend
COPY app/ ./app/
COPY data/demo/ ./data/demo/
COPY evals/ ./evals/

# Copy built frontend
COPY --from=web-builder /web/dist ./web/dist

# Pre-ingest demo corpus at build time so the container starts ready
RUN cd app && python ingest.py ../data/demo

EXPOSE 8000

CMD ["uvicorn", "app.api:app", "--host", "0.0.0.0", "--port", "8000"]
