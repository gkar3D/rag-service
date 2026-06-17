"""RAG pipeline: embed → retrieve → generate (streaming)."""

from __future__ import annotations

import asyncio
import time
from typing import AsyncIterator

from openai import AsyncOpenAI
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import Distance, VectorParams
from fastembed import TextEmbedding

from .fallback import get_model_chain, record_error, record_success
from .pricing import compute_cost
from .security import build_system_prompt, build_user_message

VECTOR_SIZE = 384
TOP_K = 5

_model: TextEmbedding | None = None
_qdrant: AsyncQdrantClient | None = None
_openai: AsyncOpenAI | None = None
_collection: str = "rag_chunks"
_semaphore: asyncio.Semaphore = asyncio.Semaphore(20)


def init_rag(
    qdrant_url: str,
    qdrant_api_key: str | None,
    collection: str,
    openrouter_api_key: str,
) -> None:
    global _model, _qdrant, _openai, _collection
    _model = TextEmbedding("sentence-transformers/all-MiniLM-L6-v2")
    _qdrant = AsyncQdrantClient(url=qdrant_url, api_key=qdrant_api_key)
    _openai = AsyncOpenAI(
        api_key=openrouter_api_key,
        base_url="https://openrouter.ai/api/v1",
    )
    _collection = collection


def embed(text: str) -> list[float]:
    """Embed text synchronously using fastembed (ONNX, no torch)."""
    assert _model is not None
    return next(_model.embed([text])).tolist()


async def retrieve(vector: list[float]) -> list[tuple[str, str]]:
    """Return list of (chunk_id, text) tuples."""
    assert _qdrant is not None
    results = await _qdrant.search(
        collection_name=_collection,
        query_vector=vector,
        limit=TOP_K,
        with_payload=True,
    )
    return [(str(r.id), r.payload.get("text", "")) for r in results]


async def generate_stream(
    query: str,
    chunks: list[tuple[str, str]],
    model: str,
    tier: str,
) -> AsyncIterator[dict]:
    """
    Yields dicts:
      {"type": "token", "content": "..."}
      {"type": "done", "usage": {...}, "cost_usd": ..., "model": ..., "sources": [...]}
    """
    assert _openai is not None

    system_prompt = build_system_prompt([text for _, text in chunks])
    user_message = build_user_message(query)
    sources = [chunk_id for chunk_id, _ in chunks]
    model_chain = get_model_chain(model, tier)

    async with _semaphore:
        for attempt_model in model_chain:
            try:
                stream = await _openai.chat.completions.create(
                    model=attempt_model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_message},
                    ],
                    stream=True,
                    stream_options={"include_usage": True},
                )

                input_tokens = 0
                output_tokens = 0

                async for chunk in stream:
                    if chunk.choices and chunk.choices[0].delta.content:
                        yield {"type": "token", "content": chunk.choices[0].delta.content}
                    if hasattr(chunk, "usage") and chunk.usage:
                        input_tokens = chunk.usage.prompt_tokens
                        output_tokens = chunk.usage.completion_tokens

                cost = compute_cost(attempt_model, input_tokens, output_tokens)
                record_success(attempt_model)
                yield {
                    "type": "done",
                    "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens},
                    "cost_usd": cost,
                    "model": attempt_model,
                    "sources": sources,
                    "fallback_used": attempt_model != model,
                }
                return

            except Exception as e:
                record_error(attempt_model)
                continue

        yield {
            "type": "error",
            "detail": "All models failed or circuit breakers open",
        }
