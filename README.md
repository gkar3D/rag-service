# RAG Service

Production-grade Retrieval-Augmented Generation API with `/ask` and streaming `/chat/stream` endpoints.

## Quick Start

### 1. Prerequisites

- Python 3.11+
- [Qdrant Cloud](https://cloud.qdrant.io) (free tier) — or run locally: `docker run -p 6333:6333 qdrant/qdrant`
- [OpenRouter](https://openrouter.ai) API key
- [Upstash Redis](https://upstash.com) (optional, for rate limiting)

### 2. Setup

```bash
cd rag-service
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Linux/Mac

pip install -r requirements.txt

cp .env.example .env
# Fill in your keys in .env
```

### 3. Index the document

```bash
python -m scripts.index --source data/source.md
```

### 4. Run the server

```bash
uvicorn app.main:app --reload --port 8000
```

### 5. Test

```bash
# Non-streaming /ask endpoint
curl -X POST http://localhost:8000/ask \
  -H "X-API-Key: demo-free" \
  -H "Content-Type: application/json" \
  -d '{"query": "What is the twelve-factor app methodology?"}'

# Streaming endpoint
curl -N -X POST http://localhost:8000/chat/stream \
  -H "X-API-Key: demo-free" \
  -H "Content-Type: application/json" \
  -d '{"query": "What is the twelve-factor app methodology?"}'
```

## API Keys (demo)

| Key | Tier | Rate Limit | Models |
|-----|------|-----------|--------|
| `demo-free` | free | 5,000 tokens/min | llama-3.1-8b, gemini-flash |
| `demo-pro` | pro | 20,000 tokens/min | llama-3.1-70b, gemini-pro |
| `demo-enterprise` | enterprise | 100,000 tokens/min | gpt-4o, claude-3.5-sonnet |

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/health` | Health check — returns `{"status":"ok"}` |
| `POST` | `/ask` | Non-streaming Q&A — returns full JSON answer |
| `POST` | `/chat/stream` | Server-Sent Events streaming |

### /ask Response Format

```json
{
  "answer": "The twelve-factor app is...",
  "sources": ["chunk-id-1", "chunk-id-2"],
  "cost_usd": 0.0001,
  "cache_hit": false
}
```

### /chat/stream SSE Format

```
data: {"type":"token","content":"The twelve-factor"}
data: {"type":"token","content":" app is..."}
data: {"type":"done","usage":{"input_tokens":1240,"output_tokens":85},"cost_usd":0.0001,"cache_hit":false,"sources":["abc123"]}
```

## Docker

### Run with Docker Compose (recommended)

```bash
# Copy and fill .env
cp .env.example .env

# Start all services (RAG + Qdrant + Redis + Langfuse)
docker compose up -d

# Index documents
docker compose exec rag python -m scripts.index --source data/source.md

# Test /ask
curl -X POST http://localhost:8000/ask \
  -H "X-API-Key: demo-free" \
  -H "Content-Type: application/json" \
  -d '{"query": "What is twelve-factor?"}'
```

### Build images manually

```bash
# Multi-stage optimized image
docker build -t rag-service:latest .

# Naive baseline image
docker build -f Dockerfile.naive -t rag-service:naive .
```

## Container Metrics

Measured on Windows 11, Docker 29.5.3, cold build from local cache (sentence-transformers model baked in).

| Метрика | Naive | Multi-stage |
|---------|-------|-------------|
| Image size | 16 GB | 14.7 GB |
| Build time (cold, з кешем шарів) | ~1 min 20 sec | ~1 min |
| Rebuild after code change | ~1 min 20 sec (pip re-runs) | **~13 sec** (only last COPY layer) |
| Cold start (до /health=ok) | ~35 sec | ~30 sec |

> **Key win:** multi-stage separates the build layer (compiler, wheels) from the runtime layer.
> Changing only `app/` code rebuilds just the last `COPY app ./app` layer — ~13 sec vs full pip reinstall.
>
> Both images are large (~15+ GB) because `sentence-transformers/all-MiniLM-L6-v2` is baked in at build time.
> To shrink further: remove `RUN python -c "from sentence_transformers..."` and download the model at first run,
> or mount it as a volume.

## Architecture

```
POST /ask  (or /chat/stream)
  │
  ├─ auth (X-API-Key header → tier)
  ├─ rate limit (Redis token bucket)
  ├─ validate query (injection defense)
  ├─ embed (sentence-transformers all-MiniLM-L6-v2)
  │
  ├─ semantic cache lookup (Qdrant cosine ≥ 0.92)
  │   └─ HIT → return cached answer
  │
  ├─ vector search (Qdrant top-5 chunks)
  ├─ LLM stream (OpenRouter + fallback chain + circuit breaker)
  ├─ store in semantic cache
  └─ log cost (SQLite)
```

## Deploy to Fly.io

```bash
fly auth login
fly launch --no-deploy
fly secrets set OPENROUTER_API_KEY=sk-or-... QDRANT_URL=https://... QDRANT_API_KEY=...
fly deploy
```
