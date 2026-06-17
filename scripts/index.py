"""
Document indexing script.

Usage:
    python -m scripts.index --source data/source.md

Splits the document into chunks, embeds them with sentence-transformers,
and upserts into the Qdrant chunks collection.
"""

import argparse
import asyncio
import re
import uuid
from pathlib import Path

from dotenv import load_dotenv
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams
from fastembed import TextEmbedding

load_dotenv()

VECTOR_SIZE = 384
CHUNK_SIZE = 400       # max words per chunk
CHUNK_OVERLAP = 50     # words overlap between chunks


def load_and_split(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    # Split on markdown headings or double newlines
    sections = re.split(r"\n#{1,3} ", text)
    chunks: list[str] = []
    for section in sections:
        words = section.split()
        for i in range(0, max(1, len(words) - CHUNK_OVERLAP), CHUNK_SIZE - CHUNK_OVERLAP):
            chunk = " ".join(words[i : i + CHUNK_SIZE])
            if chunk.strip():
                chunks.append(chunk.strip())
    return chunks


async def index_document(source_path: str, collection: str, qdrant_url: str, qdrant_api_key: str | None):
    path = Path(source_path)
    print(f"Loading {path}...")
    chunks = load_and_split(path)
    print(f"Split into {len(chunks)} chunks")

    print("Loading embedding model...")
    model = TextEmbedding("sentence-transformers/all-MiniLM-L6-v2")

    print("Embedding chunks...")
    embeddings = list(model.embed(chunks))

    print(f"Connecting to Qdrant at {qdrant_url}...")
    client = AsyncQdrantClient(url=qdrant_url, api_key=qdrant_api_key)

    # Recreate collection
    existing = [c.name for c in (await client.get_collections()).collections]
    if collection in existing:
        print(f"Deleting existing collection '{collection}'...")
        await client.delete_collection(collection)

    await client.create_collection(
        collection_name=collection,
        vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
    )
    print(f"Created collection '{collection}'")

    points = [
        PointStruct(
            id=str(uuid.uuid4()),
            vector=emb.tolist(),
            payload={"text": chunk, "chunk_index": i},
        )
        for i, (chunk, emb) in enumerate(zip(chunks, embeddings))
    ]

    # Upload in batches of 100
    batch_size = 100
    for i in range(0, len(points), batch_size):
        batch = points[i : i + batch_size]
        await client.upsert(collection_name=collection, points=batch)
        print(f"Uploaded {min(i + batch_size, len(points))}/{len(points)} chunks")

    print("Indexing complete!")
    await client.close()


if __name__ == "__main__":
    import os

    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default="data/source.md")
    parser.add_argument("--collection", default=os.getenv("QDRANT_COLLECTION", "rag_chunks"))
    parser.add_argument("--qdrant-url", default=os.getenv("QDRANT_URL", "http://localhost:6333"))
    parser.add_argument("--qdrant-api-key", default=os.getenv("QDRANT_API_KEY", ""))
    args = parser.parse_args()

    asyncio.run(
        index_document(
            source_path=args.source,
            collection=args.collection,
            qdrant_url=args.qdrant_url,
            qdrant_api_key=args.qdrant_api_key or None,
        )
    )
