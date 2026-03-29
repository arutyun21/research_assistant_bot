"""
Qdrant local store for article chunks.
Uses file-based persistence (./qdrant_data) — no Docker needed.
All heavy operations are wrapped in asyncio.to_thread.
"""
import os
import uuid
import asyncio
import logging
import numpy as np
from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    VectorParams,
    PointStruct,
    Filter,
    FieldCondition,
    MatchValue,
    FilterSelector,
)
from config import VECTOR_SIZE

logger = logging.getLogger(__name__)

COLLECTION = "research_articles"
_client: QdrantClient | None = None


def _get_client() -> QdrantClient:
    global _client
    if _client is None:
        _client = QdrantClient(url=os.getenv("QDRANT_URL", "http://localhost:6333"))
        _ensure_collection(_client)
    return _client


def _ensure_collection(client: QdrantClient) -> None:
    existing = {c.name: c for c in client.get_collections().collections}
    if COLLECTION not in existing:
        client.create_collection(
            collection_name=COLLECTION,
            vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
        )
        logger.info("Created Qdrant collection '%s' with dim=%d", COLLECTION, VECTOR_SIZE)
        return

    # Check if vector size matches current model — recreate if not
    info = client.get_collection(COLLECTION)
    existing_dim = info.config.params.vectors.size
    if existing_dim != VECTOR_SIZE:
        logger.warning(
            "Vector size mismatch: collection has dim=%d but current model uses dim=%d. "
            "Recreating collection — all indexed articles will need to be re-opened.",
            existing_dim, VECTOR_SIZE,
        )
        client.delete_collection(COLLECTION)
        client.create_collection(
            collection_name=COLLECTION,
            vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
        )
        logger.info("Recreated Qdrant collection '%s' with dim=%d", COLLECTION, VECTOR_SIZE)


def _point_id(article_key: str, chunk_index: int) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{article_key}:{chunk_index}"))


def _user_filter(user_id: int, article_key: str | None = None) -> Filter:
    conditions = [FieldCondition(key="user_id", match=MatchValue(value=user_id))]
    if article_key:
        conditions.append(FieldCondition(key="article_key", match=MatchValue(value=article_key)))
    return Filter(must=conditions)


# ── Write ─────────────────────────────────────────────────────────────────────

def _upsert(chunks: list[dict], embeddings: np.ndarray) -> None:
    points = [
        PointStruct(
            id=_point_id(c["article_key"], c["chunk_index"]),
            vector=embeddings[i].tolist(),
            payload=c,
        )
        for i, c in enumerate(chunks)
    ]
    _get_client().upsert(collection_name=COLLECTION, points=points)


async def upsert_chunks(chunks: list[dict], embeddings: np.ndarray) -> None:
    await asyncio.to_thread(_upsert, chunks, embeddings)


# ── Read ──────────────────────────────────────────────────────────────────────

def _search(query_vector: np.ndarray, user_id: int, article_key: str | None, top_k: int) -> list[dict]:
    results = _get_client().query_points(
        collection_name=COLLECTION,
        query=query_vector.tolist(),
        query_filter=_user_filter(user_id, article_key),
        limit=top_k,
        with_payload=True,
    ).points
    return [r.payload for r in results]


async def search_chunks(
    query_vector: np.ndarray,
    user_id: int,
    article_key: str | None = None,
    top_k: int = 20,
) -> list[dict]:
    return await asyncio.to_thread(_search, query_vector, user_id, article_key, top_k)


def _count(user_id: int) -> int:
    result = _get_client().count(
        collection_name=COLLECTION,
        count_filter=_user_filter(user_id),
        exact=True,
    )
    return result.count


async def count_user_chunks(user_id: int) -> int:
    return await asyncio.to_thread(_count, user_id)


# ── Delete ────────────────────────────────────────────────────────────────────

def _delete(user_id: int, article_key: str | None = None) -> None:
    _get_client().delete(
        collection_name=COLLECTION,
        points_selector=FilterSelector(filter=_user_filter(user_id, article_key)),
    )


async def delete_article_chunks(article_key: str, user_id: int) -> None:
    await asyncio.to_thread(_delete, user_id, article_key)


async def delete_user_kb(user_id: int) -> None:
    await asyncio.to_thread(_delete, user_id)
