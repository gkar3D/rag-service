"""Semantic cache backed by Qdrant.

The same embedding vector used for RAG retrieval is reused here —
no second embedding call is made.
"""

import json
import uuid
from dataclasses import dataclass

from qdrant_client import AsyncQdrantClient
from qdrant_client.models import (
    Distance,
    PointStruct,
    VectorParams,
    ScoredPoint,
)

CACHE_THRESHOLD = 0.92
VECTOR_SIZE = 384

_client: AsyncQdrantClient | None = None
_collection: str = "rag_cache"


def init_cache(qdrant_url: str, qdrant_api_key: str | None, collection: str) -> None:
    global _client, _collection
    _client = AsyncQdrantClient(url=qdrant_url, api_key=qdrant_api_key)
    _collection = collection


@dataclass
class CacheEntry:
    answer: str
    sources: list[str]


async def ensure_collection() -> None:
    if _client is None:
        return
    existing = [c.name for c in (await _client.get_collections()).collections]
    if _collection not in existing:
        await _client.create_collection(
            collection_name=_collection,
            vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
        )


async def get_cached(vector: list[float]) -> CacheEntry | None:
    if _client is None:
        return None
    results: list[ScoredPoint] = await _client.search(
        collection_name=_collection,
        query_vector=vector,
        limit=1,
        score_threshold=CACHE_THRESHOLD,
    )
    if not results:
        return None
    payload = results[0].payload or {}
    return CacheEntry(
        answer=payload.get("answer", ""),
        sources=payload.get("sources", []),
    )


async def store_cache(vector: list[float], answer: str, sources: list[str]) -> None:
    if _client is None:
        return
    await _client.upsert(
        collection_name=_collection,
        points=[
            PointStruct(
                id=str(uuid.uuid4()),
                vector=vector,
                payload={"answer": answer, "sources": sources},
            )
        ],
    )
