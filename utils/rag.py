"""
RAG pipeline:
  index_article  — chunk + embed + upsert into Qdrant
  retrieve_chunks — embed query → search Qdrant → rerank → return top-K with metadata

Chunking strategy:
  - Token-based sizing via tiktoken (cl100k_base)
  - Recursive splitting: paragraph → sentence → word level
  - Sentence-aware: never cuts mid-sentence when possible
  - Overlap by token count for boundary continuity
"""
import re
import logging
import tiktoken
from sources.base import Article
from utils.embedder import embed_documents, embed_query
from utils.qdrant_store import upsert_chunks, search_chunks

logger = logging.getLogger(__name__)

CHUNK_TOKENS = 300          # target tokens per chunk (~1200-1500 chars)
OVERLAP_TOKENS = 50         # overlap between consecutive chunks
RETRIEVE_CANDIDATES = 20    # fetched from Qdrant before reranking
RERANK_TOP_K = 5            # returned after reranking

_tokenizer = tiktoken.get_encoding("cl100k_base")

# Recursive separators: try coarser splits first, fall back to finer
_SEPARATORS = ["\n\n", "\n", r"(?<=[.!?])\s+(?=[A-Z\"\'])", r"\s+"]


# ── Chunking ──────────────────────────────────────────────────────────────────

def _count_tokens(text: str) -> int:
    return len(_tokenizer.encode(text))


def _decode_tokens(tokens: list[int]) -> str:
    return _tokenizer.decode(tokens)


def _recursive_split(text: str, sep_index: int = 0) -> list[str]:
    """Split text recursively until every segment fits within CHUNK_TOKENS."""
    if _count_tokens(text) <= CHUNK_TOKENS:
        return [text] if text.strip() else []

    if sep_index >= len(_SEPARATORS):
        # Hard token split as last resort
        tokens = _tokenizer.encode(text)
        return [
            _decode_tokens(tokens[i: i + CHUNK_TOKENS])
            for i in range(0, len(tokens), CHUNK_TOKENS)
        ]

    sep = _SEPARATORS[sep_index]
    parts = re.split(sep, text) if sep_index >= 2 else text.split(sep)
    parts = [p.strip() for p in parts if p.strip()]

    if len(parts) <= 1:
        return _recursive_split(text, sep_index + 1)

    result: list[str] = []
    for part in parts:
        if _count_tokens(part) <= CHUNK_TOKENS:
            result.append(part)
        else:
            result.extend(_recursive_split(part, sep_index + 1))
    return result


def _merge_segments(segments: list[str]) -> list[str]:
    """Merge small segments into CHUNK_TOKENS-sized chunks with OVERLAP_TOKENS overlap."""
    chunks: list[str] = []
    current_ids: list[int] = []

    for seg in segments:
        seg_ids = _tokenizer.encode(seg)
        if len(current_ids) + len(seg_ids) + 1 <= CHUNK_TOKENS:
            if current_ids:
                current_ids.append(_tokenizer.encode(" ")[0])  # space separator
            current_ids.extend(seg_ids)
        else:
            if current_ids:
                chunks.append(_decode_tokens(current_ids).strip())
                # Keep last OVERLAP_TOKENS as context for next chunk
                current_ids = current_ids[-OVERLAP_TOKENS:] + seg_ids
            else:
                current_ids = seg_ids

    if current_ids:
        chunks.append(_decode_tokens(current_ids).strip())

    return [c for c in chunks if _count_tokens(c) >= 20]


def _chunk_text(text: str) -> list[str]:
    segments = _recursive_split(text)
    return _merge_segments(segments)


def _position_label(i: int, total: int) -> str:
    pct = i / max(total - 1, 1)
    if pct < 0.15:  return "Introduction"
    if pct < 0.40:  return "Background / Methods"
    if pct < 0.70:  return "Results"
    if pct < 0.85:  return "Discussion"
    return "Conclusion"


def make_article_key(article: Article) -> str:
    return f"{article.source}:{article.article_id or article.url[:80]}"


# ── Index ─────────────────────────────────────────────────────────────────────

async def index_article(article: Article, content: str, user_id: int) -> int:
    """Chunk, embed and store article in Qdrant. Returns chunk count."""
    chunks_text = _chunk_text(content)
    if not chunks_text:
        return 0

    total = len(chunks_text)
    embeddings = await embed_documents(chunks_text)
    article_key = make_article_key(article)

    chunks_meta = [
        {
            "text": text,
            "article_key": article_key,
            "article_title": article.title,
            "article_url": article.url,
            "source": article.source_label(),
            "chunk_index": i,
            "total_chunks": total,
            "position_label": _position_label(i, total),
            "user_id": user_id,
        }
        for i, text in enumerate(chunks_text)
    ]

    await upsert_chunks(chunks_meta, embeddings)
    logger.debug("Indexed %d chunks for: %s", total, article.title)
    return total


# ── Retrieve ──────────────────────────────────────────────────────────────────

async def retrieve_chunks(
    question: str,
    user_id: int,
    article_key: str | None = None,
    top_k: int = RERANK_TOP_K,
) -> list[dict]:
    """
    Retrieve relevant chunks for a question.
    article_key=None  → cross-article search across all stored articles
    article_key=...   → per-article search (filtered)
    """
    from utils.reranker import rerank_chunks  # avoid circular import at module load

    q_vector = await embed_query(question)
    candidates = await search_chunks(q_vector, user_id, article_key, top_k=RETRIEVE_CANDIDATES)

    if not candidates:
        return []

    reranked = await rerank_chunks(question, candidates)
    return reranked[:top_k]
