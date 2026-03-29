"""
BGE reranker used for two purposes:
  rerank()        — reranks search result articles by relevance to query
  rerank_chunks() — reranks RAG candidate chunks by relevance to question

Model is configured via RERANKER_MODEL in .env:
  BAAI/bge-reranker-v2-m3  — multilingual, 100+ languages (default)
  BAAI/bge-reranker-base   — English-only, fast
"""
import asyncio
import logging
from sentence_transformers import CrossEncoder
from sources.base import Article
from config import RERANKER_MODEL

logger = logging.getLogger(__name__)

_model: CrossEncoder | None = None


def _get_model() -> CrossEncoder:
    global _model
    if _model is None:
        logger.info("Loading reranker model %s...", RERANKER_MODEL)
        _model = CrossEncoder(RERANKER_MODEL)
        logger.info("Reranker model loaded.")
    return _model


def _deduplicate(articles: list[Article]) -> list[Article]:
    seen: set[str] = set()
    unique = []
    for a in articles:
        key = a.title.lower().strip()[:80]
        if key not in seen:
            seen.add(key)
            unique.append(a)
    return unique


async def rerank(query: str, articles: list[Article]) -> list[Article]:
    """Deduplicate then rerank search result articles."""
    if not articles:
        return articles

    articles = _deduplicate(articles)

    def _score() -> list[float]:
        pairs = [(query, f"{a.title}. {a.abstract[:300]}") for a in articles]
        return _get_model().predict(pairs).tolist()

    try:
        scores = await asyncio.to_thread(_score)
        return [a for _, a in sorted(zip(scores, articles), key=lambda x: x[0], reverse=True)]
    except Exception:
        logger.exception("Search reranker failed")
        return articles


async def rerank_chunks(question: str, chunks: list[dict]) -> list[dict]:
    """Rerank RAG candidate chunks by relevance to question."""
    if not chunks:
        return chunks

    def _score() -> list[float]:
        pairs = [(question, c["text"]) for c in chunks]
        return _get_model().predict(pairs).tolist()

    try:
        scores = await asyncio.to_thread(_score)
        return [c for _, c in sorted(zip(scores, chunks), key=lambda x: x[0], reverse=True)]
    except Exception:
        logger.exception("RAG reranker failed")
        return chunks
