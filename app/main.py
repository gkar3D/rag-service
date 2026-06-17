"""FastAPI RAG service — main entrypoint."""

from __future__ import annotations

import json
import time
import uuid
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from .auth import AuthContext, get_auth


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    openrouter_api_key: str = ""
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str = ""
    qdrant_collection: str = "rag_chunks"
    qdrant_cache_collection: str = "rag_cache"
    redis_url: str = ""
    db_path: str = "./cost_tracking.db"
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_host: str = "https://cloud.langfuse.com"
    api_keys: str = "demo-free:free,demo-pro:pro,demo-enterprise:enterprise"


settings = Settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    from .auth import init_api_keys
    from .cache import ensure_collection, init_cache
    from .cost_tracker import init_tracker, setup_db
    from .observability import init_langfuse
    from .rag import init_rag
    from .rate_limit import init_redis

    init_api_keys(settings.api_keys)
    init_rag(
        qdrant_url=settings.qdrant_url,
        qdrant_api_key=settings.qdrant_api_key or None,
        collection=settings.qdrant_collection,
        openrouter_api_key=settings.openrouter_api_key,
    )
    init_cache(
        qdrant_url=settings.qdrant_url,
        qdrant_api_key=settings.qdrant_api_key or None,
        collection=settings.qdrant_cache_collection,
    )
    if settings.redis_url:
        init_redis(settings.redis_url)
    init_tracker(settings.db_path)
    await setup_db()
    await ensure_collection()
    if settings.langfuse_public_key:
        init_langfuse(
            settings.langfuse_public_key,
            settings.langfuse_secret_key,
            settings.langfuse_host,
        )
    yield


app = FastAPI(title="RAG Service", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    model: str | None = None


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/usage/today")
async def usage_today(auth: AuthContext = Depends(get_auth)):
    """Return aggregated cost and token usage for today (UTC)."""
    from .cost_tracker import get_usage_today
    return await get_usage_today(auth.api_key)


class AskResponse(BaseModel):
    answer: str
    sources: list[str] = []
    cost_usd: float = 0.0
    cache_hit: bool = False
    fallback_used: bool = False
    model: str = ""


@app.post("/ask", response_model=AskResponse)
async def ask(
    body: ChatRequest,
    request: Request,
    auth: AuthContext = Depends(get_auth),
):
    """Non-streaming /ask endpoint — collects full answer and returns JSON."""
    from .cache import get_cached, store_cache
    from .cost_tracker import log_request
    from .observability import Trace
    from .rag import embed, generate_stream, retrieve
    from .rate_limit import check_rate_limit
    from .security import validate_query

    query = validate_query(body.query)
    model = body.model or auth.default_model

    if auth.allowed_models and model not in auth.allowed_models:
        raise HTTPException(
            status_code=403,
            detail=f"Model {model!r} not available on {auth.tier} tier",
        )

    await check_rate_limit(auth.api_key, 100, auth.rate_limit_tokens)

    request_id = str(uuid.uuid4())
    t_start = time.time()
    trace = Trace(name="rag_ask", metadata={"request_id": request_id})

    embed_span = trace.span("embed")
    vector = embed(query)
    embed_span.end()

    cache_span = trace.span("cache_lookup")
    cached = await get_cached(vector)
    cache_span.end()

    if cached:
        latency_ms = int((time.time() - t_start) * 1000)
        await log_request(
            request_id=request_id,
            api_key=auth.api_key,
            model="cache",
            input_tokens=0,
            output_tokens=0,
            cost_usd=0.0,
            latency_ms=latency_ms,
            ttft_ms=latency_ms,
            cache_hit=True,
            fallback_used=False,
        )
        trace.update(output=cached.answer, metadata={"cache_hit": True})
        return AskResponse(
            answer=cached.answer,
            sources=cached.sources,
            cost_usd=0.0,
            cache_hit=True,
        )

    retrieve_span = trace.span("retrieve")
    chunks = await retrieve(vector)
    retrieve_span.end()

    generate_span = trace.span("generate", input=query)
    full_answer: list[str] = []
    done_data: dict = {}

    async for event in generate_stream(query, chunks, model, auth.tier):
        if event["type"] == "token":
            full_answer.append(event["content"])
        elif event["type"] == "done":
            done_data = event
        elif event["type"] == "error":
            raise HTTPException(status_code=502, detail=event["detail"])

    generate_span.end()

    answer_text = "".join(full_answer)
    if answer_text and chunks:
        await store_cache(
            vector=vector,
            answer=answer_text,
            sources=done_data.get("sources", []),
        )

    latency_ms = int((time.time() - t_start) * 1000)
    usage = done_data.get("usage", {})
    actual_tokens = usage.get("input_tokens", 0) + usage.get("output_tokens", 0)

    await log_request(
        request_id=request_id,
        api_key=auth.api_key,
        model=done_data.get("model", model),
        input_tokens=usage.get("input_tokens", 0),
        output_tokens=usage.get("output_tokens", 0),
        cost_usd=done_data.get("cost_usd", 0.0),
        latency_ms=latency_ms,
        ttft_ms=latency_ms,
        cache_hit=False,
        fallback_used=done_data.get("fallback_used", False),
    )
    trace.update(output=answer_text, metadata={"cost_usd": done_data.get("cost_usd")})

    if actual_tokens > 100:
        await check_rate_limit(auth.api_key, actual_tokens - 100, auth.rate_limit_tokens)

    return AskResponse(
        answer=answer_text,
        sources=done_data.get("sources", []),
        cost_usd=done_data.get("cost_usd", 0.0),
        cache_hit=False,
        fallback_used=done_data.get("fallback_used", False),
        model=done_data.get("model", model),
    )


@app.post("/chat/stream")
async def chat_stream(
    body: ChatRequest,
    request: Request,
    auth: AuthContext = Depends(get_auth),
):
    from .cache import get_cached, store_cache
    from .cost_tracker import log_request
    from .observability import Trace
    from .rag import embed, generate_stream, retrieve
    from .rate_limit import check_rate_limit
    from .security import validate_query

    query = validate_query(body.query)
    model = body.model or auth.default_model

    # Validate model access
    if auth.allowed_models and model not in auth.allowed_models:
        raise HTTPException(
            status_code=403,
            detail=f"Model {model!r} not available on {auth.tier} tier",
        )

    # Rate limit with estimated token cost (pre-check with 100 tokens)
    await check_rate_limit(auth.api_key, 100, auth.rate_limit_tokens)

    request_id = str(uuid.uuid4())
    t_start = time.time()
    trace = Trace(name="rag_request", metadata={"request_id": request_id})

    async def event_stream() -> AsyncIterator[str]:
        nonlocal t_start

        # Embed (one call, reused for cache + retrieval)
        embed_span = trace.span("embed")
        vector = embed(query)
        embed_span.end()

        # Check semantic cache
        cache_span = trace.span("cache_lookup")
        cached = await get_cached(vector)
        cache_span.end()

        if cached:
            # Stream cached answer token-by-token
            for word in cached.answer.split(" "):
                if await request.is_disconnected():
                    return
                yield f"data: {json.dumps({'type': 'token', 'content': word + ' '})}\n\n"

            cost = 0.0
            latency_ms = int((time.time() - t_start) * 1000)
            done_payload = {
                "type": "done",
                "usage": {"input_tokens": 0, "output_tokens": 0},
                "cost_usd": cost,
                "cache_hit": True,
                "sources": cached.sources,
            }
            yield f"data: {json.dumps(done_payload)}\n\n"

            await log_request(
                request_id=request_id,
                api_key=auth.api_key,
                model="cache",
                input_tokens=0,
                output_tokens=0,
                cost_usd=0.0,
                latency_ms=latency_ms,
                ttft_ms=latency_ms,
                cache_hit=True,
                fallback_used=False,
            )
            trace.update(output=cached.answer, metadata={"cache_hit": True})
            return

        # Retrieve relevant chunks
        retrieve_span = trace.span("retrieve")
        chunks = await retrieve(vector)
        retrieve_span.end()

        # Stream LLM response
        generate_span = trace.span("generate", input=query)
        ttft_ms: int = 0
        full_answer: list[str] = []
        done_data: dict = {}
        first_token = True

        async for event in generate_stream(query, chunks, model, auth.tier):
            if await request.is_disconnected():
                break

            if event["type"] == "token":
                if first_token:
                    ttft_ms = int((time.time() - t_start) * 1000)
                    first_token = False
                full_answer.append(event["content"])
                yield f"data: {json.dumps({'type': 'token', 'content': event['content']})}\n\n"

            elif event["type"] == "done":
                done_data = event
                done_data["cache_hit"] = False
                yield f"data: {json.dumps(done_data)}\n\n"

            elif event["type"] == "error":
                yield f"data: {json.dumps({'type': 'error', 'detail': event['detail']})}\n\n"
                return

        generate_span.end()

        # Cache the new answer
        answer_text = "".join(full_answer)
        if answer_text and chunks:
            await store_cache(
                vector=vector,
                answer=answer_text,
                sources=done_data.get("sources", []),
            )

        latency_ms = int((time.time() - t_start) * 1000)
        usage = done_data.get("usage", {})
        await log_request(
            request_id=request_id,
            api_key=auth.api_key,
            model=done_data.get("model", model),
            input_tokens=usage.get("input_tokens", 0),
            output_tokens=usage.get("output_tokens", 0),
            cost_usd=done_data.get("cost_usd", 0.0),
            latency_ms=latency_ms,
            ttft_ms=ttft_ms,
            cache_hit=False,
            fallback_used=done_data.get("fallback_used", False),
        )
        trace.update(output=answer_text, metadata={"cost_usd": done_data.get("cost_usd")})

        # Update rate limit with actual token usage
        actual_tokens = usage.get("input_tokens", 0) + usage.get("output_tokens", 0)
        if actual_tokens > 100:
            await check_rate_limit(auth.api_key, actual_tokens - 100, auth.rate_limit_tokens)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )

# test change
# test change
