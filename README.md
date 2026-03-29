# Research Agent — Telegram Bot

A Telegram bot that searches academic papers and news, fetches full text, builds a persistent
vector knowledge base, and lets you ask questions with cited answers — in English or Russian.

---

## Table of Contents

1. [Features](#features)
2. [Quick Start](#quick-start)
3. [Architecture Overview](#architecture-overview)
4. [How Each Part Works](#how-each-part-works)
   - [Search Pipeline](#search-pipeline)
   - [Content Fetching](#content-fetching)
   - [RAG & Knowledge Base](#rag--knowledge-base)
   - [Language Support](#language-support)
   - [AI Provider](#ai-provider)
   - [Reranking](#reranking)
   - [Export & Citations](#export--citations)
5. [Bot Commands & Flow](#bot-commands--flow)
6. [Project Structure](#project-structure)
7. [Configuration](#configuration)
8. [Model Downloads](#model-downloads)
9. [Data Storage](#data-storage)

---

## Features

| Feature | Details |
|---------|---------|
| Multi-source search | arXiv, PubMed, Semantic Scholar, Google News — in parallel |
| Smart reranking | BGE cross-encoder reranks all results before showing them |
| Full text fetching | arXiv HTML/PDF, open-access PDFs, news articles via trafilatura |
| Persistent RAG | Qdrant (Docker) — every article you open is indexed and stays indexed |
| Per-article Q&A | Ask questions about the currently selected article |
| Cross-article Q&A | `/ask` searches across ALL articles you have ever opened |
| Cited answers | Every answer includes `[1][2]` inline citations with source + position |
| Summaries | Structured AI summary (topic / findings / methods / conclusions) |
| Export | Download article as Markdown or PDF with full Cyrillic support |
| Original PDF | Download the actual paper PDF (arXiv and open-access Semantic Scholar) |
| BibTeX | One-click citation for LaTeX |
| Related articles | Semantic Scholar recommendations, reranked by relevance |
| Configurable results | `/results N` — set how many articles to show (1–40) |
| Russian + English | Full UI, summaries, and Q&A in Russian or English — switchable with `/lang` |
| Multilingual RAG | BGE-M3 embedder and reranker handle Russian questions over English articles |

---

## Quick Start

### Option A — Docker Compose (recommended)

Everything runs in Docker: bot + Qdrant, auto-restart, shared model cache.

```bash
# 1. Enter the project
cd research_agent

# 2. Configure environment
cp .env.example .env
# Edit .env — fill in TELEGRAM_TOKEN and at least one AI key

# 3. Build and start
docker compose up -d

# 4. Watch logs
docker compose logs -f bot
```

### Option B — Local bot + Docker Qdrant

```bash
# 1. Set Python version (3.11+ required)
pyenv local 3.12.12

# 2. Create virtual environment
python -m venv .venv
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Configure environment
cp .env.example .env
# Edit .env — fill in TELEGRAM_TOKEN and at least one AI key

# 5. Start Qdrant in Docker
docker compose up -d qdrant
# Dashboard: http://localhost:6333/dashboard

# 6. (Optional) Pre-download models
python -c "
from sentence_transformers import SentenceTransformer, CrossEncoder
SentenceTransformer('BAAI/bge-m3')
CrossEncoder('BAAI/bge-reranker-v2-m3')
print('Models ready.')
"

# 7. Run
python bot.py
```

---

## Architecture Overview

```
User message
     │
     ▼
┌─────────────────────────────────────────────────────────────────┐
│                         Telegram Bot                            │
│                                                                 │
│  State machine per user:                                        │
│  IDLE ──► RESULTS_SHOWN ──► ARTICLE_ACTIVE                     │
│    ▲              │                  │                          │
│    └──────────────┴──── /new ────────┘                          │
└──────┬──────────────────────┬────────────────────┬─────────────┘
       │                      │                    │
       ▼                      ▼                    ▼
  Search pipeline       Article loader        /ask command
       │                      │                    │
       ▼                      ▼                    ▼
┌─────────────┐    ┌──────────────────┐   ┌───────────────────┐
│  4 Sources  │    │  Content Fetcher │   │   RAG Retrieval   │
│  (parallel) │    │  + RAG Indexer   │   │  (all articles)   │
│             │    │                  │   │                   │
│  arXiv      │    │  HTML / PDF /    │   │  Qdrant search    │
│  PubMed     │    │  trafilatura     │   │  → BGE reranker   │
│  Sem.Scholar│    │       │          │   │  → LLM answer     │
│  News       │    │       ▼          │   │  + citations      │
└──────┬──────┘    │  Qdrant upsert   │   └───────────────────┘
       │           │  (Docker volume) │
       ▼           └──────────────────┘
  BGE reranker
       │
       ▼
  Top-N results
  shown to user
```

---

## How Each Part Works

### Search Pipeline

When you send a topic (or use `/search`):

1. **Four sources are queried in parallel** using `asyncio.gather`:
   - **arXiv** — via the official `arxiv` Python library
   - **PubMed** — via NCBI E-utilities REST API (no key needed, optional key for higher rate limit)
   - **Semantic Scholar** — via the free Graph API (`/paper/search`)
   - **Google News** — via RSS feed + `feedparser`

2. Each source returns up to `N/2` candidates (minimum 8), where N is your result limit.

3. Results are **deduplicated** (same title from multiple sources → keep one).

4. All candidates are **reranked** by the BGE cross-encoder against your query.

5. The top N are shown, paginated 5 per page.

```
Query: "transformer attention mechanism"

arXiv      ──► 8 results ─┐
PubMed     ──► 8 results ─┤
Sem.Scholar──► 8 results ─┼──► deduplicate (28 → 22) ──► BGE rerank ──► top 10
News       ──► 8 results ─┘
```

**Results list indicators:**
- 🔓 open access — full text is likely fetchable
- 🔒 abstract only — confirmed abstract-only source (PubMed)

---

### Content Fetching

When you select an article, the bot tries to get the best available text:

```
arXiv article
    │
    ├─► 1. Try HTML version  (arxiv.org/html/{id})     ← clean full text, ~2023+
    │         success? ──► use it
    │
    ├─► 2. Try PDF extraction  (arxiv.org/pdf/{id})    ← full text, all papers
    │         pypdf extracts text from up to 60 pages
    │         success? ──► use it
    │
    └─► 3. Fallback: abstract page                     ← abstract only

Semantic Scholar (open access)
    │
    ├─► URL ends in .pdf?  ──► pypdf extraction
    └─► Otherwise          ──► trafilatura web scraper

PubMed
    └─► trafilatura scrape of pubmed page              ← abstract only (journal paywall)

News
    └─► trafilatura scrape of article URL              ← usually full text
```

The article card tells you what was loaded:
- `Full text • RAG indexed (84 chunks)` — full text successfully fetched and indexed
- `Abstract only — Q&A based on abstract` — only abstract available

---

### RAG & Knowledge Base

**RAG** (Retrieval-Augmented Generation) means: instead of sending the entire article to the AI
on every question (slow, expensive, imprecise), we split it into chunks, embed them into vectors,
and retrieve only the most relevant sections per question.

#### Indexing (happens when you open an article)

```
Full text (e.g. 40,000 chars)
         │
         ▼
   Chunking — recursive + sentence-aware + token-based
   (see Chunking Strategy below)
         │
         ▼
   ~50–120 chunks (~300 tokens each)
         │
         ▼
   BGE embedder (BAAI/bge-m3 by default — multilingual)
   Each chunk → 1024-dimensional vector
         │
         ▼
   Qdrant upsert (Docker, persistent volume)
   Each point stored with payload:
   {
     text:           "chunk text...",
     article_key:    "arxiv:2301.12345v2",
     article_title:  "Attention Is All You Need",
     article_url:    "https://arxiv.org/abs/...",
     source:         "arXiv",
     chunk_index:    12,
     total_chunks:   84,
     position_label: "Results",      ← estimated from position in document
     user_id:        123456789
   }
```

**Position labels** are estimated from where the chunk falls in the document:

```
0%──────15%──────40%──────70%──────85%──────100%
  Intro   Background/   Results   Discussion  Conclusion
           Methods
```

In Russian UI, position labels are translated: Введение / Предпосылки·Методы / Результаты / Обсуждение / Заключение.

#### Chunking Strategy

Three ideas combined into one pipeline:

**1. Recursive splitting** — tries to break at the coarsest natural boundary first, falling back to finer ones only when needed:

```
Try \n\n (paragraph break)   ← best: keeps paragraphs intact
  → if chunk still too big, try \n (line break)
    → if still too big, try sentence boundary (. ! ? followed by capital)
      → if still too big, try word boundary
        → last resort: hard token slice
```

**2. Sentence awareness** — sentence boundary detection uses regex `(?<=[.!?])\s+(?=[A-Z])` so a chunk never ends mid-sentence when avoidable. Academic abbreviations like "Fig. 1" or "et al." are handled gracefully because the regex requires the next character to be an uppercase letter.

**3. Token-based sizing** — chunk size is measured in tokens (via `tiktoken cl100k_base`), not characters. This matters because:
- A 800-character chunk of dense math ≈ 300 tokens
- A 800-character chunk of sparse bullet points ≈ 150 tokens
- Token-based sizing gives consistent context density regardless of text style

```
Settings:
  CHUNK_TOKENS   = 300   (~1200–1500 chars of normal prose)
  OVERLAP_TOKENS = 50    (~2–3 sentences carried into the next chunk)
```

#### Retrieval (happens on every question)

```
User question: "What datasets were used for evaluation?"
         │
         ▼
   BGE-M3 embed query (multilingual — works in Russian and English)
         │
         ▼
   Qdrant ANN search
   Filter: user_id = me, article_key = current article   ← per-article mode
   OR
   Filter: user_id = me                                  ← /ask cross-article mode
   Returns top 20 candidates
         │
         ▼
   BGE reranker (bge-reranker-v2-m3)
   Scores each (question, chunk) pair precisely
   Returns top 5 chunks
         │
         ▼
   Sent to LLM as numbered context:
   [1] (Results) From "Attention Is All You Need" (arXiv):
   ...chunk text...
         │
         ▼
   LLM answer with [1][2] inline citations
         │
         ▼
   Bot appends Sources block:
   [1] Attention Is All You Need · arXiv · Results
   [2] Attention Is All You Need · arXiv · Background / Methods
```

#### Cross-article `/ask`

The same pipeline but without the `article_key` filter — Qdrant searches across ALL articles
you have ever opened. Answers will cite multiple different articles.

#### Persistence

Qdrant runs in Docker with a named volume (`qdrant_storage`). Your knowledge base survives bot
restarts, Docker restarts, and even re-creating the container — data lives in the volume.

```bash
docker compose up -d qdrant
open http://localhost:6333/dashboard   # inspect collections and chunks
```

Use `/clear_kb` to wipe your knowledge base (deletes your chunks, not the volume).

---

### Language Support

The bot supports **English** and **Russian**. On first launch, `/start` shows a language picker.
You can switch at any time with `/lang`.

**What changes by language:**
- All UI text, button labels, status messages, error messages
- AI answers (summaries + Q&A) — the LLM reads English article chunks but writes in Russian
- Citation position labels (Introduction → Введение, Results → Результаты, etc.)

**What stays in the original language:**
- Article titles, authors, abstracts — never modified
- RAG chunks in Qdrant — always stored in the article's native language

**How Russian Q&A works:**

The multilingual BGE-M3 embedder maps Russian questions and English article chunks into the
same vector space, so retrieval works correctly cross-language. The reranker (bge-reranker-v2-m3)
also handles Russian question vs English chunk pairs natively.

The LLM receives English chunks as context and a system instruction:
> *"You MUST write your entire response in Russian. The source texts may be in English — read them in English but respond in Russian."*

This produces accurate Russian answers with proper academic terminology.

---

### AI Provider

The bot works with either **Anthropic** or **OpenAI** — set whichever key you have:

```
ANTHROPIC_API_KEY set  ──► uses claude-sonnet-4-6
OPENAI_API_KEY set     ──► uses gpt-4o
Both set               ──► Anthropic takes priority
Neither set            ──► error at startup
```

The active provider is shown in `/help`.

---

### Reranking

Two-stage reranking is used in two different places:

#### 1. Search result reranking

After collecting results from all sources:

```
(query, "title. abstract[:300]") pairs
         │
         ▼
BGE reranker scores each pair
         │
         ▼
Sorted by score → top N shown
```

Works in Russian — `bge-reranker-v2-m3` handles cross-language pairs natively.

#### 2. RAG chunk reranking

After vector search retrieves 20 candidates:

```
(question, chunk_text) pairs
         │
         ▼
BGE reranker scores each pair precisely
(cross-encoder reads both texts together, much more accurate than cosine similarity)
         │
         ▼
Top 5 sent to LLM
```

**Why two stages?**
Vector search (cosine similarity) is fast but approximate. The cross-encoder reranker is slower
but reads question and chunk together, capturing precise relevance. Two stages give the best of both.

---

### Export & Citations

#### Export Markdown / PDF

When you export an article:

```
Full text available?
    │
    ├── YES ──► Export contains:
    │           - Metadata (title, authors, source, URL, date)
    │           - Full article text
    │           - Q&A session (if any questions were asked)
    │
    └── NO  ──► Export contains:
                - Metadata
                - Abstract
                - AI Summary (generated automatically if not already done)
                - Q&A session (if any)
```

PDF export uses **DejaVu Sans** (installed in Docker via `fonts-dejavu-core`) which fully supports
Cyrillic, Latin, Greek, and most Unicode ranges. Russian summaries and Q&A export correctly.

#### BibTeX

Generated from article metadata. Entry type is chosen by source:
- arXiv → `@misc` with `eprint` and `archivePrefix = {arXiv}`
- PubMed → `@article` with PMID in `note`
- Others → `@article` with `journal` set to source name

#### Original PDF download

Available for arXiv and open-access Semantic Scholar articles. Downloads the actual
publisher/preprint PDF — not a generated one.

---

## Bot Commands & Flow

### Typical session

```
You:  /start

Bot:  Choose your language:
      [🇬🇧 English]  [🇷🇺 Русский]

You:  [clicks 🇷🇺 Русский]

Bot:  🇷🇺 Язык установлен: Русский.

      Research Agent — поиск статей, чтение полного текста, вопросы и ответы.
      ...

You:  квантовая коррекция ошибок

Bot:  🔍 Поиск по теме квантовая коррекция ошибок…

      Найдено статей: 10  (страница 1/2)

      📐 1. Surface Code Thresholds... (arXiv · 2024 · 🔓 открытый доступ)
      🔬 2. Topological Quantum Codes... (PubMed · 2023 · 🔒 только аннотация)

      [1] [2] [3] [4] [5]    [Далее →]

You:  [нажимает 1]

Bot:  ✅ Surface Code Thresholds...

      📚 Источник: arXiv
      👤 Авторы: Smith J., Lee K. et al.
      📅 Опубликовано: 2024-01-15

      📝 Полный текст • Проиндексировано (67 фрагментов)

      💬 Задайте вопрос или воспользуйтесь кнопками ниже.

      [✍️ Резюме]  [🔗 Похожие]
      [📄 Экспорт MD]  [📕 Экспорт PDF]
      [BibTeX]  [📥 Скачать оригинал PDF]
      [← К результатам]

You:  Какой порог частоты ошибок они достигают?

Bot:  Авторы демонстрируют пороговую частоту ошибок 1,1% для деполяризующего шума [1],
      улучшая предыдущие результаты 0,75% [2].

      Источники:
      [1] Surface Code Thresholds · arXiv · Результаты
      [2] Surface Code Thresholds · arXiv · Предпосылки / Методы
```

### All commands

| Command | Description |
|---------|-------------|
| `<topic>` | Search all sources for a topic |
| `/search <topic>` | Same as above, explicit |
| `/ask <question>` | RAG search across all indexed articles |
| `/results <n>` | Set number of results to show (1–40, default 10) |
| `/summarize` | Summarize the currently selected article |
| `/back` | Return to the last results list |
| `/new` | Start a fresh search (preserves language) |
| `/lang` | Switch language (EN / RU) |
| `/clear_kb` | Delete your entire knowledge base from Qdrant |
| `/help` | Show help message |

---

## Project Structure

```
research_agent/
│
├── bot.py                      Main bot — handlers, session state, UI
├── config.py                   Loads .env — API keys, model config, vector size
├── requirements.txt
├── .env.example
├── Dockerfile
├── docker-compose.yml
│
├── sources/                    Search sources
│   ├── base.py                 Article dataclass
│   ├── arxiv_source.py         arXiv API via `arxiv` library
│   ├── pubmed_source.py        NCBI E-utilities (esearch + esummary + efetch)
│   ├── semantic_scholar.py     Semantic Scholar Graph API
│   └── news_source.py          Google News RSS via feedparser
│
├── utils/
│   ├── i18n.py                 All UI strings in English and Russian
│   ├── content_fetcher.py      Fetches full text: HTML → PDF → abstract fallback
│   ├── embedder.py             BGE embedder — configurable via EMBEDDING_MODEL
│   ├── qdrant_store.py         Qdrant CRUD — upsert, search, delete, count
│   ├── rag.py                  Full RAG pipeline: chunk → embed → index → retrieve
│   ├── reranker.py             BGE reranker — configurable via RERANKER_MODEL
│   ├── exporter.py             Export to Markdown and PDF (fpdf2 + DejaVu fonts)
│   ├── citations.py            BibTeX generation
│   └── related.py              Semantic Scholar recommendations API
│
└── agents/
    └── claude_agent.py         LLM calls — answer_question + summarize_article
```

---

## Configuration

Copy `.env.example` to `.env` and fill in:

```env
# Required
TELEGRAM_TOKEN=your_telegram_bot_token

# AI provider — set one or both (Anthropic takes priority if both set)
ANTHROPIC_API_KEY=sk-ant-...
OPENAI_API_KEY=sk-...

# Optional — increases PubMed rate limit from 3 to 10 req/s
PUBMED_API_KEY=your_ncbi_api_key

# Model config — multilingual by default
EMBEDDING_MODEL=BAAI/bge-m3
RERANKER_MODEL=BAAI/bge-reranker-v2-m3
```

**Getting a Telegram token:** open [@BotFather](https://t.me/BotFather) → `/newbot` → copy the token.

**Getting a PubMed API key:** register at [NCBI](https://www.ncbi.nlm.nih.gov/account/) → API Key Management.

---

## Model Downloads

All models are downloaded automatically on first use and cached in `~/.cache/huggingface/hub/`
(or in the `huggingface_cache` Docker volume when running via Docker Compose).

Models are configured via `EMBEDDING_MODEL` and `RERANKER_MODEL` in `.env`.

#### Multilingual (default) — Russian, English, 100+ languages

| Model | Size | Purpose |
|-------|------|---------|
| `BAAI/bge-m3` | ~2.2 GB | Embedding chunks and queries |
| `BAAI/bge-reranker-v2-m3` | ~1.1 GB | Reranking search results and RAG chunks |
| `tiktoken cl100k_base` | ~2 MB | Token counting for chunk sizing |

**Total: ~3.3 GB**, one-time download.

#### English-only (faster, smaller)

| Model | Size | Purpose |
|-------|------|---------|
| `BAAI/bge-base-en-v1.5` | ~440 MB | Embedding |
| `BAAI/bge-reranker-base` | ~280 MB | Reranking |

**Total: ~720 MB**. Set in `.env`:
```env
EMBEDDING_MODEL=BAAI/bge-base-en-v1.5
RERANKER_MODEL=BAAI/bge-reranker-base
```

> **Note:** switching models changes the vector dimension (1024 → 768 or vice versa).
> The bot detects this on startup and recreates the Qdrant collection automatically.
> Previously indexed articles will need to be re-opened.

To pre-download before running:

```bash
# Multilingual (default)
python -c "
from sentence_transformers import SentenceTransformer, CrossEncoder
SentenceTransformer('BAAI/bge-m3')
CrossEncoder('BAAI/bge-reranker-v2-m3')
print('Multilingual models ready.')
"

# English-only
python -c "
from sentence_transformers import SentenceTransformer, CrossEncoder
SentenceTransformer('BAAI/bge-base-en-v1.5')
CrossEncoder('BAAI/bge-reranker-base')
print('English models ready.')
"
```

To clear the cache:

```bash
rm -rf ~/.cache/huggingface/hub/models--BAAI--bge-m3
rm -rf ~/.cache/huggingface/hub/models--BAAI--bge-reranker-v2-m3
```

---

## Data Storage

| What | Where | Cleared by |
|------|-------|------------|
| Vector knowledge base | Docker volume `qdrant_storage` | `/clear_kb` or `docker volume rm qdrant_storage` |
| Session state (current search, selected article, language) | In-memory Python dict | Bot restart |
| HuggingFace model cache | Docker volume `huggingface_cache` (or `~/.cache/huggingface/hub/` locally) | Manual deletion |

The knowledge base is **per-user** — each Telegram user ID has its own isolated set of chunks
in Qdrant. Multiple users can share the same bot without seeing each other's data.
