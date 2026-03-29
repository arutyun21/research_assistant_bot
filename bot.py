import asyncio
import logging
import re
from dataclasses import dataclass, field
from html import escape
from typing import Optional

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import BadRequest
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)
from telegram.constants import ParseMode

from config import TELEGRAM_TOKEN, PUBMED_API_KEY
from sources.base import Article
from sources.arxiv_source import search_arxiv
from sources.pubmed_source import search_pubmed
from sources.semantic_scholar import search_semantic_scholar
from sources.news_source import search_news
from utils.content_fetcher import fetch_article_content, download_pdf_bytes
from utils.exporter import export_markdown, export_pdf
from utils.citations import bibtex
from utils.related import fetch_related
from utils.reranker import rerank
from utils.rag import index_article, retrieve_chunks, make_article_key
from utils.qdrant_store import count_user_chunks, delete_user_kb
from utils.i18n import t, translate_position
from agents.claude_agent import answer_question, summarize_article, active_provider

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logging.getLogger("pypdf").setLevel(logging.ERROR)
logger = logging.getLogger(__name__)

# ── States ────────────────────────────────────────────────────────────────────
IDLE = 0
RESULTS_SHOWN = 1
ARTICLE_ACTIVE = 2

RESULTS_PER_PAGE = 5
MAX_HISTORY_MSGS = 20
DEFAULT_TOP_N = 10
FETCH_PER_SOURCE = 8
MAX_TOP_N = 40


# ── Session ───────────────────────────────────────────────────────────────────
@dataclass
class Session:
    state: int = IDLE
    query: str = ""
    results: list[Article] = field(default_factory=list)
    page: int = 0
    selected_article: Optional[Article] = None
    article_content: str = ""
    article_key: str = ""        # Qdrant filter key for current article
    rag_chunk_count: int = 0     # how many chunks were indexed (for display)
    summary: str = ""
    conversation_history: list[dict] = field(default_factory=list)
    top_n: int = DEFAULT_TOP_N
    lang: str = "en"


sessions: dict[int, Session] = {}


def get_session(user_id: int) -> Session:
    if user_id not in sessions:
        sessions[user_id] = Session()
    return sessions[user_id]


# ── Search ────────────────────────────────────────────────────────────────────
async def search_all_sources(query: str, top_n: int = DEFAULT_TOP_N) -> list[Article]:
    per_source = max(FETCH_PER_SOURCE, top_n // 2)
    tasks = [
        search_arxiv(query, max_results=per_source),
        search_pubmed(query, max_results=per_source, api_key=PUBMED_API_KEY),
        search_semantic_scholar(query, max_results=per_source),
        search_news(query, max_results=per_source),
    ]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    articles: list[Article] = []
    for r in results:
        if isinstance(r, list):
            articles.extend(r)
    return (await rerank(query, articles))[:top_n]


# ── UI helpers ────────────────────────────────────────────────────────────────
def _truncate(text: str, max_len: int) -> str:
    return text if len(text) <= max_len else text[: max_len - 1] + "\u2026"


def _slug(title: str) -> str:
    slug = re.sub(r"[^\w\s-]", "", title.lower())
    slug = re.sub(r"[\s_-]+", "_", slug).strip("_")
    return slug[:60] or "article"


def build_results_page(results: list[Article], page: int, lang: str = "en") -> tuple[str, InlineKeyboardMarkup]:
    start = page * RESULTS_PER_PAGE
    end = min(start + RESULTS_PER_PAGE, len(results))
    page_results = results[start:end]
    total_pages = (len(results) + RESULTS_PER_PAGE - 1) // RESULTS_PER_PAGE

    lines = [t("results_header", lang, n=len(results), page=page + 1, total=total_pages) + "\n"]
    for i, article in enumerate(page_results):
        idx = start + i
        meta_parts = [escape(article.source_label())]
        if article.year():
            meta_parts.append(article.year())
        if article.short_authors():
            meta_parts.append(escape(article.short_authors()))
        access = t("open_access", lang) if article.full_text_likely else t("abstract_only", lang)
        meta_parts.append(access)

        lines.append(
            f'{article.source_icon()} <b>{idx + 1}.</b> '
            f'<a href="{escape(article.url)}">{escape(_truncate(article.title, 100))}</a>\n'
            f"   <i>{' | '.join(meta_parts)}</i>"
        )

    text = "\n\n".join(lines)

    buttons, row = [], []
    for i in range(len(page_results)):
        row.append(InlineKeyboardButton(str(start + i + 1), callback_data=f"sel:{start + i}"))
        if len(row) == 5:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(t("prev", lang), callback_data=f"pg:{page - 1}"))
    if end < len(results):
        nav.append(InlineKeyboardButton(t("next", lang), callback_data=f"pg:{page + 1}"))
    if nav:
        buttons.append(nav)

    return text, InlineKeyboardMarkup(buttons)


def build_article_card(article: Article, content_loaded: bool, chunk_count: int = 0, lang: str = "en") -> str:
    if content_loaded and chunk_count:
        content_note = t("full_text_indexed", lang, n=chunk_count)
    elif content_loaded:
        content_note = t("full_text_loaded", lang)
    else:
        content_note = t("abstract_note", lang)

    return (
        f"\u2705 <b>{escape(article.title)}</b>\n\n"
        f"{t('card_source', lang, source=escape(article.source_label()))}\n"
        f"{t('card_authors', lang, authors=escape(article.short_authors() or t('unknown_authors', lang)))}\n"
        f"{t('card_published', lang, date=escape(article.published or '—'))}\n"
        f"\U0001f517 <a href=\"{escape(article.url)}\">{t('card_read', lang)}</a>\n\n"
        f"\U0001f4dd {content_note}\n\n"
        f"{t('card_prompt', lang)}"
    )


def build_article_keyboard(article: Article, lang: str = "en") -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(t("btn_summarize", lang), callback_data="summarize:"),
            InlineKeyboardButton(t("btn_related", lang), callback_data="related:"),
        ],
        [
            InlineKeyboardButton(t("btn_export_md", lang), callback_data="export:md"),
            InlineKeyboardButton(t("btn_export_pdf", lang), callback_data="export:pdf"),
        ],
        [InlineKeyboardButton(t("btn_bibtex", lang), callback_data="cite:bibtex")],
    ]
    if article.pdf_url():
        rows.append([InlineKeyboardButton(t("btn_download_pdf", lang), callback_data="orig_pdf:")])
    rows.append([InlineKeyboardButton(t("btn_back", lang), callback_data="back:")])
    return InlineKeyboardMarkup(rows)


def _format_citations(chunks: list[dict], lang: str = "en") -> str:
    """Build a deduplicated citation block from RAG chunks."""
    if not chunks:
        return ""
    lines = [f"\n<b>{t('sources_header', lang)}</b>"]
    seen: set[str] = set()
    ref = 1
    for chunk in chunks:
        key = f"{chunk['article_title']}|{chunk['position_label']}"
        if key not in seen:
            seen.add(key)
            position = translate_position(chunk['position_label'], lang)
            lines.append(
                f"[{ref}] <a href=\"{escape(chunk['article_url'])}\">"
                f"{escape(chunk['article_title'])}</a>"
                f" \u00b7 {escape(chunk['source'])}"
                f" \u00b7 {escape(position)}"
            )
            ref += 1
    return "\n".join(lines)


# ── Handlers ──────────────────────────────────────────────────────────────────
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton("\U0001f1ec\U0001f1e7 English", callback_data="lang:en"),
        InlineKeyboardButton("\U0001f1f7\U0001f1fa Русский", callback_data="lang:ru"),
    ]])
    await update.message.reply_text("Choose your language / Выберите язык:", reply_markup=keyboard)


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    lang = get_session(update.effective_user.id).lang
    await update.message.reply_text(
        t("help", lang, provider=escape(active_provider())),
        parse_mode=ParseMode.HTML,
    )


async def cmd_lang(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton("\U0001f1ec\U0001f1e7 English", callback_data="lang:en"),
        InlineKeyboardButton("\U0001f1f7\U0001f1fa Русский", callback_data="lang:ru"),
    ]])
    await update.message.reply_text("Choose your language / Выберите язык:", reply_markup=keyboard)


async def cmd_new(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    session = get_session(user_id)
    sessions[user_id] = Session(top_n=session.top_n, lang=session.lang)
    await update.message.reply_text(t("new_prompt", session.lang))


async def cmd_results(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    session = get_session(update.effective_user.id)
    lang = session.lang
    if not context.args:
        await update.message.reply_text(
            t("results_current", lang, n=session.top_n, max=MAX_TOP_N),
            parse_mode=ParseMode.HTML,
        )
        return
    try:
        n = int(context.args[0])
        if not 1 <= n <= MAX_TOP_N:
            raise ValueError
    except ValueError:
        await update.message.reply_text(t("results_invalid", lang, max=MAX_TOP_N))
        return
    session.top_n = n
    await update.message.reply_text(
        t("results_set", lang, n=n, per_source=max(FETCH_PER_SOURCE, n // 2)),
        parse_mode=ParseMode.HTML,
    )


async def cmd_search(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = " ".join(context.args).strip()
    if not query:
        lang = get_session(update.effective_user.id).lang
        await update.message.reply_text(t("search_usage", lang), parse_mode=ParseMode.HTML)
        return
    await _do_search(update, context, query)


async def cmd_back(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    session = get_session(update.effective_user.id)
    if not session.results:
        await update.message.reply_text(t("back_empty", session.lang))
        return
    session.state = RESULTS_SHOWN
    text, keyboard = build_results_page(session.results, session.page, session.lang)
    await update.message.reply_text(
        text, reply_markup=keyboard, parse_mode=ParseMode.HTML, disable_web_page_preview=True
    )


async def cmd_summarize(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    session = get_session(update.effective_user.id)
    lang = session.lang
    if not session.selected_article:
        await update.message.reply_text(t("select_first", lang))
        return
    msg = await update.message.reply_text(t("summarizing", lang))
    try:
        summary = await _get_or_generate_summary(session)
        await msg.edit_text(
            f"<b>{t('summary_title', lang, title=escape(session.selected_article.title))}</b>\n\n{summary}",
            parse_mode=ParseMode.HTML,
        )
    except Exception as exc:
        logger.exception("Summarize error")
        await msg.edit_text(t("error", lang, err=escape(str(exc))), parse_mode=ParseMode.HTML)


async def cmd_ask(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Cross-article RAG: search across ALL indexed articles."""
    user_id = update.effective_user.id
    session = get_session(user_id)
    lang = session.lang
    question = " ".join(context.args).strip()
    if not question:
        await update.message.reply_text(t("ask_usage", lang), parse_mode=ParseMode.HTML)
        return

    total = await count_user_chunks(user_id)
    if total == 0:
        await update.message.reply_text(t("kb_empty", lang))
        return

    msg = await update.message.reply_text(t("kb_searching", lang, n=total))
    try:
        chunks = await retrieve_chunks(question, user_id, article_key=None)
        if not chunks:
            await msg.edit_text(t("kb_no_results", lang))
            return
        answer = await answer_question(question, chunks, [], language=lang)
        citations = _format_citations(chunks, lang)
        full = (answer + citations)[:4000]
        await msg.edit_text(full, parse_mode=ParseMode.HTML)
    except Exception as exc:
        logger.exception("/ask error")
        await msg.edit_text(t("error", lang, err=escape(str(exc))), parse_mode=ParseMode.HTML)


async def cmd_clear_kb(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    lang = get_session(user_id).lang
    await delete_user_kb(user_id)
    await update.message.reply_text(t("kb_cleared", lang))


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    session = get_session(update.effective_user.id)
    text = update.message.text.strip()
    if session.state == ARTICLE_ACTIVE:
        await _answer_question(update, session, text)
    else:
        await _do_search(update, context, text)


async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    try:
        await query.answer()
    except BadRequest:
        # Callback query expired (bot restarted while buttons were pending) — ignore
        return

    user_id = update.effective_user.id
    session = get_session(user_id)
    lang = session.lang
    data = query.data

    if data.startswith("lang:"):
        chosen = data.split(":", 1)[1]
        session.lang = chosen
        lang = chosen
        await query.edit_message_text(t("lang_changed", lang))
        await query.message.reply_text(
            t("help", lang, provider=escape(active_provider())),
            parse_mode=ParseMode.HTML,
        )

    elif data.startswith("pg:"):
        page = int(data.split(":", 1)[1])
        session.page = page
        text, keyboard = build_results_page(session.results, page, lang)
        await query.edit_message_text(
            text, reply_markup=keyboard, parse_mode=ParseMode.HTML, disable_web_page_preview=True
        )

    elif data.startswith("sel:"):
        idx = int(data.split(":", 1)[1])
        article = session.results[idx]
        await query.edit_message_text(
            t("loading", lang, title=escape(article.title)),
            parse_mode=ParseMode.HTML,
        )
        await _load_article(query, session, article, user_id)

    elif data == "summarize:":
        if not session.selected_article:
            return
        msg = await query.message.reply_text(t("summarizing", lang))
        try:
            summary = await _get_or_generate_summary(session)
            await msg.edit_text(
                f"<b>{t('summary_title', lang, title=escape(session.selected_article.title))}</b>\n\n{summary}",
                parse_mode=ParseMode.HTML,
            )
        except Exception as exc:
            await msg.edit_text(t("error", lang, err=escape(str(exc))), parse_mode=ParseMode.HTML)

    elif data == "back:":
        session.state = RESULTS_SHOWN
        text, keyboard = build_results_page(session.results, session.page, lang)
        await query.edit_message_text(
            text, reply_markup=keyboard, parse_mode=ParseMode.HTML, disable_web_page_preview=True
        )

    elif data == "related:":
        if not session.selected_article:
            return
        msg = await query.message.reply_text(t("finding_related", lang))
        try:
            related = await fetch_related(session.selected_article, max_results=10)
            if not related:
                await msg.edit_text(t("no_related", lang))
                return
            related = await rerank(session.selected_article.title, related)
            session.results = related
            session.page = 0
            session.state = RESULTS_SHOWN
            text, keyboard = build_results_page(related, 0, lang)
            await msg.edit_text(
                text, reply_markup=keyboard, parse_mode=ParseMode.HTML, disable_web_page_preview=True
            )
        except Exception as exc:
            await msg.edit_text(t("error", lang, err=escape(str(exc))), parse_mode=ParseMode.HTML)

    elif data == "orig_pdf:":
        if not session.selected_article:
            return
        pdf_url = session.selected_article.pdf_url()
        if not pdf_url:
            await query.answer(t("no_pdf", lang), show_alert=True)
            return
        msg = await query.message.reply_text(t("downloading_pdf", lang))
        try:
            pdf_bytes = await download_pdf_bytes(pdf_url)
            if not pdf_bytes:
                await msg.edit_text(t("pdf_failed", lang))
                return
            await msg.delete()
            await query.message.reply_document(
                document=pdf_bytes,
                filename=_slug(session.selected_article.title) + "_original.pdf",
                caption=f"\U0001f4e5 <b>{escape(session.selected_article.title)}</b>",
                parse_mode=ParseMode.HTML,
            )
        except Exception as exc:
            logger.exception("PDF download error")
            await msg.edit_text(t("error", lang, err=escape(str(exc))), parse_mode=ParseMode.HTML)

    elif data.startswith("export:"):
        fmt = data.split(":", 1)[1]
        if not session.selected_article:
            return
        try:
            is_full_text = len(session.article_content) > len(session.selected_article.abstract) + 100
            if not is_full_text and not session.summary:
                gen_msg = await query.message.reply_text(t("generating_summary", lang))
                session.summary = await _get_or_generate_summary(session)
                await gen_msg.delete()

            content = session.article_content or session.selected_article.abstract

            if fmt == "md":
                md = export_markdown(
                    session.selected_article, content, is_full_text,
                    session.summary, session.conversation_history,
                )
                await query.message.reply_document(
                    document=md.encode("utf-8"),
                    filename=_slug(session.selected_article.title) + ".md",
                    caption=f"\U0001f4c4 {escape(session.selected_article.title)}",
                    parse_mode=ParseMode.HTML,
                )
            elif fmt == "pdf":
                pdf_bytes = await asyncio.to_thread(
                    export_pdf, session.selected_article, content,
                    is_full_text, session.summary, session.conversation_history,
                )
                await query.message.reply_document(
                    document=pdf_bytes,
                    filename=_slug(session.selected_article.title) + ".pdf",
                    caption=f"\U0001f4d5 {escape(session.selected_article.title)}",
                    parse_mode=ParseMode.HTML,
                )
        except Exception as exc:
            logger.exception("Export error")
            await query.message.reply_text(t("export_failed", lang, err=escape(str(exc))), parse_mode=ParseMode.HTML)

    elif data.startswith("cite:"):
        if not session.selected_article:
            return
        try:
            citation = bibtex(session.selected_article)
            await query.message.reply_text(
                f"<b>{t('bibtex_title', lang)}</b>\n\n<pre>{escape(citation)}</pre>",
                parse_mode=ParseMode.HTML,
            )
        except Exception as exc:
            await query.message.reply_text(t("error", lang, err=escape(str(exc))), parse_mode=ParseMode.HTML)


# ── Core logic ────────────────────────────────────────────────────────────────
async def _do_search(update: Update, context: ContextTypes.DEFAULT_TYPE, query: str) -> None:
    user_id = update.effective_user.id
    old_session = get_session(user_id)
    lang = old_session.lang
    top_n = old_session.top_n
    msg = await update.message.reply_text(
        t("searching", lang, query=escape(query)),
        parse_mode=ParseMode.HTML,
    )
    results = await search_all_sources(query, top_n=top_n)
    if not results:
        await msg.edit_text(t("no_results", lang))
        return
    session = Session(state=RESULTS_SHOWN, query=query, results=results, top_n=top_n, lang=lang)
    sessions[user_id] = session
    text, keyboard = build_results_page(results, 0, lang)
    await msg.edit_text(
        text, reply_markup=keyboard, parse_mode=ParseMode.HTML, disable_web_page_preview=True
    )


async def _load_article(query, session: Session, article: Article, user_id: int) -> None:
    content = await fetch_article_content(article.url, article.source, article.article_id)
    if not content:
        content = article.abstract

    session.selected_article = article
    session.article_content = content
    session.article_key = make_article_key(article)
    session.summary = ""
    session.rag_chunk_count = 0
    session.state = ARTICLE_ACTIVE
    session.conversation_history = []

    content_loaded = len(content) > len(article.abstract) + 100

    if content_loaded:
        try:
            n = await index_article(article, content, user_id)
            session.rag_chunk_count = n
        except Exception:
            logger.exception("RAG indexing failed")
    else:
        # Index abstract anyway so it's searchable via /ask
        try:
            n = await index_article(article, content, user_id)
            session.rag_chunk_count = n
        except Exception:
            logger.exception("Abstract indexing failed")

    card = build_article_card(article, content_loaded, chunk_count=session.rag_chunk_count, lang=session.lang)
    await query.edit_message_text(
        card, reply_markup=build_article_keyboard(article, session.lang),
        parse_mode=ParseMode.HTML, disable_web_page_preview=True,
    )


async def _get_or_generate_summary(session: Session) -> str:
    if session.summary:
        return session.summary
    content = session.article_content or session.selected_article.abstract
    session.summary = await summarize_article(session.selected_article.title, content, language=session.lang)
    return session.summary


async def _answer_question(update: Update, session: Session, question: str) -> None:
    lang = session.lang
    msg = await update.message.reply_text(t("thinking", lang))
    try:
        user_id = update.effective_user.id
        chunks = await retrieve_chunks(
            question,
            user_id,
            article_key=session.article_key or None,
        )
        if not chunks:
            await msg.edit_text(t("no_chunks", lang))
            return

        answer = await answer_question(question, chunks, session.conversation_history, language=lang)
        citations = _format_citations(chunks, lang)

        session.conversation_history.append({"role": "user", "content": question})
        session.conversation_history.append({"role": "assistant", "content": answer})
        if len(session.conversation_history) > MAX_HISTORY_MSGS:
            session.conversation_history = session.conversation_history[-MAX_HISTORY_MSGS:]

        full = (answer + citations)[:4000]
        await msg.edit_text(full, parse_mode=ParseMode.HTML)
    except Exception as exc:
        logger.exception("Q&A error")
        await msg.edit_text(t("error", lang, err=escape(str(exc))), parse_mode=ParseMode.HTML)


# ── Entry point ───────────────────────────────────────────────────────────────
def main() -> None:
    if not TELEGRAM_TOKEN:
        raise RuntimeError("TELEGRAM_TOKEN is not set in .env")

    app = Application.builder().token(TELEGRAM_TOKEN).build()

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CommandHandler("lang", cmd_lang))
    app.add_handler(CommandHandler("new", cmd_new))
    app.add_handler(CommandHandler("results", cmd_results))
    app.add_handler(CommandHandler("search", cmd_search))
    app.add_handler(CommandHandler("ask", cmd_ask))
    app.add_handler(CommandHandler("back", cmd_back))
    app.add_handler(CommandHandler("summarize", cmd_summarize))
    app.add_handler(CommandHandler("clear_kb", cmd_clear_kb))
    app.add_handler(CallbackQueryHandler(handle_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

    logger.info("Bot is running...")
    app.run_polling()


if __name__ == "__main__":
    main()
