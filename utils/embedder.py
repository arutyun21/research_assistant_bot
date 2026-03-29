"""
BGE embedder for both document chunks and search queries.
Model is configured via EMBEDDING_MODEL in .env:
  BAAI/bge-m3            — multilingual, 100+ languages, 1024-dim (default)
  BAAI/bge-base-en-v1.5  — English-only, fast, 768-dim
"""
import asyncio
import logging
import numpy as np
from sentence_transformers import SentenceTransformer
from config import EMBEDDING_MODEL, VECTOR_SIZE, QUERY_PREFIX

logger = logging.getLogger(__name__)

_model: SentenceTransformer | None = None


def _get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        logger.info("Loading embedder %s...", EMBEDDING_MODEL)
        _model = SentenceTransformer(EMBEDDING_MODEL)
        logger.info("Embedder loaded. dim=%d", VECTOR_SIZE)
    return _model


async def embed_documents(texts: list[str]) -> np.ndarray:
    """Embed document chunks."""
    def _encode() -> np.ndarray:
        return _get_model().encode(
            texts,
            normalize_embeddings=True,
            batch_size=32,
            show_progress_bar=False,
        )
    return await asyncio.to_thread(_encode)


async def embed_query(question: str) -> np.ndarray:
    """Embed a user question (applies query prefix if the model requires it)."""
    def _encode() -> np.ndarray:
        text = QUERY_PREFIX + question if QUERY_PREFIX else question
        return _get_model().encode(
            [text],
            normalize_embeddings=True,
            show_progress_bar=False,
        )[0]
    return await asyncio.to_thread(_encode)
