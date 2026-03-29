import os
from dotenv import load_dotenv

load_dotenv()

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
PUBMED_API_KEY = os.getenv("PUBMED_API_KEY", "")

# ── Model config ───────────────────────────────────────────────────────────────
# Multilingual models (default) — support Russian, English, and 100+ languages
# English-only models (faster, smaller) — set these if you only need English
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-m3")
RERANKER_MODEL = os.getenv("RERANKER_MODEL", "BAAI/bge-reranker-v2-m3")

# Properties for each supported model
EMBEDDING_MODEL_CONFIGS: dict[str, dict] = {
    "BAAI/bge-m3": {
        "dim": 1024,
        "query_prefix": "",         # bge-m3 does not need a prefix
        "description": "Multilingual, 100+ languages, 1024-dim (~2.2 GB)",
    },
    "BAAI/bge-base-en-v1.5": {
        "dim": 768,
        "query_prefix": "Represent this sentence for searching relevant passages: ",
        "description": "English-only, fast, 768-dim (~440 MB)",
    },
}

RERANKER_MODEL_CONFIGS: dict[str, dict] = {
    "BAAI/bge-reranker-v2-m3": {
        "description": "Multilingual reranker, 100+ languages (~1.1 GB)",
    },
    "BAAI/bge-reranker-base": {
        "description": "English-only reranker, fast (~280 MB)",
    },
}

# Resolve active config (fall back to bge-m3 if unknown model specified)
_emb_cfg = EMBEDDING_MODEL_CONFIGS.get(EMBEDDING_MODEL, EMBEDDING_MODEL_CONFIGS["BAAI/bge-m3"])
VECTOR_SIZE: int = _emb_cfg["dim"]
QUERY_PREFIX: str = _emb_cfg["query_prefix"]
