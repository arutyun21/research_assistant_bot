"""
Internationalization — all user-visible strings in EN and RU.
Usage: from utils.i18n import t
       t("key", lang, kwarg=value)
"""

# Position labels stored in Qdrant are always English; translate for display only
POSITION_LABEL_MAP = {
    "ru": {
        "Introduction": "Введение",
        "Background / Methods": "Предпосылки / Методы",
        "Results": "Результаты",
        "Discussion": "Обсуждение",
        "Conclusion": "Заключение",
    }
}


def translate_position(label: str, lang: str) -> str:
    return POSITION_LABEL_MAP.get(lang, {}).get(label, label)


_S: dict[str, dict[str, str]] = {
    "en": {
        # ── Language picker ──────────────────────────────────────────────────
        "lang_pick": "Choose your language:",

        # ── Help / start ─────────────────────────────────────────────────────
        "help": (
            "<b>Research Agent</b> — search papers, read full text, ask questions.\n\n"
            "<b>Getting started — 3 steps:</b>\n"
            "1. <b>Search</b> — just type a topic, e.g. <i>transformer attention mechanism</i>\n"
            "2. <b>Pick an article</b> — tap a number button; full text is fetched automatically\n"
            "3. <b>Ask anything</b> — type your question; answers include cited sources\n\n"
            "<b>What the buttons do:</b>\n"
            "  \u270d\ufe0f <b>Summarize</b> — structured AI summary (topic / findings / methods / conclusions)\n"
            "  \U0001f517 <b>Related</b> — find similar articles via Semantic Scholar\n"
            "  \U0001f4c4 <b>Export MD</b> / \U0001f4d5 <b>Export PDF</b> — save article + Q&amp;A session to a file\n"
            "  \U0001f4e5 <b>Download original PDF</b> — the actual paper PDF (arXiv / open-access only)\n"
            "  \U0001f4cb <b>BibTeX</b> — citation in LaTeX format\n\n"
            "<b>Commands:</b>\n"
            "  /ask <i>question</i> — search across <u>all</u> articles you have ever opened\n"
            "  /search <i>topic</i> — start a new search\n"
            "  /results <i>N</i> — change how many results to show (default 10, max 40)\n"
            "  /summarize — summarize the currently open article\n"
            "  /back — return to the last results list\n"
            "  /new — clear session and start fresh\n"
            "  /lang — change language\n"
            "  /clear_kb — delete your entire knowledge base\n"
            "  /help — show this message\n\n"
            "<b>Sources searched:</b> arXiv \u00b7 PubMed \u00b7 Semantic Scholar \u00b7 Google News\n\n"
            "\U0001f513 Open access articles provide full text for Q&amp;A.\n"
            "\U0001f512 Abstract-only articles still work but answers are limited to the abstract.\n\n"
            "<i>AI: {provider}</i>"
        ),

        # ── Commands ─────────────────────────────────────────────────────────
        "new_prompt": "What topic would you like to research?",
        "lang_changed": "\U0001f1ec\U0001f1e7 Language set to English.",
        "results_current": "Current results limit: <b>{n}</b>\nUsage: /results &lt;number&gt; (1\u2013{max})",
        "results_invalid": "Please provide a number between 1 and {max}.",
        "results_set": "Results limit set to <b>{n}</b>. Each source will fetch up to <b>{per_source}</b> candidates.",
        "search_usage": "Usage: /search &lt;topic&gt;",
        "back_empty": "No results yet. Send a topic to search.",
        "select_first": "Please select an article first.",
        "ask_usage": "Usage: /ask &lt;question&gt;\nSearches across all articles you have opened.",
        "kb_empty": "Your knowledge base is empty. Open some articles first, then use /ask.",
        "kb_searching": "\U0001f50d Searching across your knowledge base ({n} chunks)\u2026",
        "kb_no_results": "No relevant content found in your knowledge base.",
        "kb_cleared": "\U0001f5d1 Knowledge base cleared.",

        # ── Search ───────────────────────────────────────────────────────────
        "searching": "\U0001f50d Searching for <b>{query}</b>\u2026",
        "no_results": "No results found. Try a different query.",
        "results_header": "<b>Found {n} articles</b>  (page {page}/{total})",
        "open_access": "\U0001f513 open access",
        "abstract_only": "\U0001f512 abstract only",
        "prev": "\u2190 Prev",
        "next": "Next \u2192",

        # ── Article card ─────────────────────────────────────────────────────
        "loading": "\u23f3 Loading <b>{title}</b>\u2026",
        "full_text_indexed": "Full text \u2022 RAG indexed ({n} chunks)",
        "full_text_loaded": "Full text loaded",
        "abstract_note": "Abstract only \u2014 Q&amp;A based on abstract",
        "card_source": "\U0001f4da Source: {source}",
        "card_authors": "\U0001f464 Authors: {authors}",
        "card_published": "\U0001f4c5 Published: {date}",
        "card_read": "\U0001f517 Read original",
        "card_prompt": "\U0001f4ac Ask me anything, or use the buttons below.",
        "unknown_authors": "Unknown",

        # ── Buttons ──────────────────────────────────────────────────────────
        "btn_summarize": "\u270d\ufe0f Summarize",
        "btn_related": "\U0001f517 Related",
        "btn_export_md": "\U0001f4c4 Export MD",
        "btn_export_pdf": "\U0001f4d5 Export PDF",
        "btn_bibtex": "BibTeX",
        "btn_download_pdf": "\U0001f4e5 Download original PDF",
        "btn_back": "\u2190 Back to results",

        # ── Summarize ────────────────────────────────────────────────────────
        "summarizing": "\u270d\ufe0f Summarizing\u2026",
        "summary_title": "Summary: {title}",

        # ── Related ──────────────────────────────────────────────────────────
        "finding_related": "\U0001f517 Finding related articles\u2026",
        "no_related": "No related articles found.",

        # ── Q&A ──────────────────────────────────────────────────────────────
        "thinking": "\U0001f914 Thinking\u2026",
        "no_chunks": "No relevant content found. Try rephrasing your question.",
        "sources_header": "Sources:",

        # ── Export ───────────────────────────────────────────────────────────
        "generating_summary": "\u270d\ufe0f Generating summary for export\u2026",
        "export_failed": "Export failed: {err}",

        # ── PDF download ─────────────────────────────────────────────────────
        "downloading_pdf": "\U0001f4e5 Downloading original PDF\u2026",
        "no_pdf": "No original PDF available for this source.",
        "pdf_failed": "Could not download the PDF. Try opening the link directly.",

        # ── BibTeX ───────────────────────────────────────────────────────────
        "bibtex_title": "BibTeX Citation",

        # ── Errors ───────────────────────────────────────────────────────────
        "error": "Error: {err}",
    },

    "ru": {
        # ── Language picker ──────────────────────────────────────────────────
        "lang_pick": "Выберите язык:",

        # ── Help / start ─────────────────────────────────────────────────────
        "help": (
            "<b>Research Agent</b> — поиск статей, чтение полного текста, вопросы и ответы.\n\n"
            "<b>Как начать — 3 шага:</b>\n"
            "1. <b>Поиск</b> — просто введите тему, например: <i>трансформеры и механизм внимания</i>\n"
            "2. <b>Выберите статью</b> — нажмите на номер; полный текст загрузится автоматически\n"
            "3. <b>Задайте вопрос</b> — введите вопрос; ответы содержат ссылки на источники\n\n"
            "<b>Что делают кнопки:</b>\n"
            "  \u270d\ufe0f <b>Резюме</b> — структурированное AI-резюме (тема / выводы / методы / заключение)\n"
            "  \U0001f517 <b>Похожие</b> — найти похожие статьи через Semantic Scholar\n"
            "  \U0001f4c4 <b>Экспорт MD</b> / \U0001f4d5 <b>Экспорт PDF</b> — сохранить статью + сессию вопросов в файл\n"
            "  \U0001f4e5 <b>Скачать оригинал PDF</b> — оригинальный PDF статьи (только arXiv / открытый доступ)\n"
            "  \U0001f4cb <b>BibTeX</b> — цитата в формате LaTeX\n\n"
            "<b>Команды:</b>\n"
            "  /ask <i>вопрос</i> — поиск по <u>всем</u> открытым статьям\n"
            "  /search <i>тема</i> — новый поиск\n"
            "  /results <i>N</i> — количество результатов (по умолчанию 10, максимум 40)\n"
            "  /summarize — резюме текущей статьи\n"
            "  /back — вернуться к списку результатов\n"
            "  /new — начать новый сеанс\n"
            "  /lang — сменить язык\n"
            "  /clear_kb — очистить базу знаний\n"
            "  /help — показать это сообщение\n\n"
            "<b>Источники поиска:</b> arXiv \u00b7 PubMed \u00b7 Semantic Scholar \u00b7 Google News\n\n"
            "\U0001f513 Статьи в открытом доступе — полный текст для анализа.\n"
            "\U0001f512 Только аннотация — ответы ограничены содержимым аннотации.\n\n"
            "<i>AI: {provider}</i>"
        ),

        # ── Commands ─────────────────────────────────────────────────────────
        "new_prompt": "Какую тему вы хотите исследовать?",
        "lang_changed": "\U0001f1f7\U0001f1fa Язык установлен: Русский.",
        "results_current": "Текущий лимит результатов: <b>{n}</b>\nИспользование: /results &lt;число&gt; (1\u2013{max})",
        "results_invalid": "Введите число от 1 до {max}.",
        "results_set": "Лимит результатов установлен: <b>{n}</b>. Каждый источник вернёт до <b>{per_source}</b> кандидатов.",
        "search_usage": "Использование: /search &lt;тема&gt;",
        "back_empty": "Результатов нет. Введите тему для поиска.",
        "select_first": "Сначала выберите статью.",
        "ask_usage": "Использование: /ask &lt;вопрос&gt;\nПоиск по всем открытым вами статьям.",
        "kb_empty": "База знаний пуста. Сначала откройте несколько статей, затем используйте /ask.",
        "kb_searching": "\U0001f50d Поиск по базе знаний ({n} фрагментов)\u2026",
        "kb_no_results": "Ничего не найдено в вашей базе знаний.",
        "kb_cleared": "\U0001f5d1 База знаний очищена.",

        # ── Search ───────────────────────────────────────────────────────────
        "searching": "\U0001f50d Поиск по теме <b>{query}</b>\u2026",
        "no_results": "Ничего не найдено. Попробуйте изменить запрос.",
        "results_header": "<b>Найдено статей: {n}</b>  (страница {page}/{total})",
        "open_access": "\U0001f513 открытый доступ",
        "abstract_only": "\U0001f512 только аннотация",
        "prev": "\u2190 Назад",
        "next": "Далее \u2192",

        # ── Article card ─────────────────────────────────────────────────────
        "loading": "\u23f3 Загрузка <b>{title}</b>\u2026",
        "full_text_indexed": "Полный текст \u2022 Проиндексировано ({n} фрагментов)",
        "full_text_loaded": "Полный текст загружен",
        "abstract_note": "Только аннотация \u2014 ответы на основе аннотации",
        "card_source": "\U0001f4da Источник: {source}",
        "card_authors": "\U0001f464 Авторы: {authors}",
        "card_published": "\U0001f4c5 Опубликовано: {date}",
        "card_read": "\U0001f517 Читать оригинал",
        "card_prompt": "\U0001f4ac Задайте вопрос или воспользуйтесь кнопками ниже.",
        "unknown_authors": "Неизвестно",

        # ── Buttons ──────────────────────────────────────────────────────────
        "btn_summarize": "\u270d\ufe0f Резюме",
        "btn_related": "\U0001f517 Похожие",
        "btn_export_md": "\U0001f4c4 Экспорт MD",
        "btn_export_pdf": "\U0001f4d5 Экспорт PDF",
        "btn_bibtex": "BibTeX",
        "btn_download_pdf": "\U0001f4e5 Скачать оригинал PDF",
        "btn_back": "\u2190 К результатам",

        # ── Summarize ────────────────────────────────────────────────────────
        "summarizing": "\u270d\ufe0f Создаю резюме\u2026",
        "summary_title": "Резюме: {title}",

        # ── Related ──────────────────────────────────────────────────────────
        "finding_related": "\U0001f517 Ищу похожие статьи\u2026",
        "no_related": "Похожие статьи не найдены.",

        # ── Q&A ──────────────────────────────────────────────────────────────
        "thinking": "\U0001f914 Думаю\u2026",
        "no_chunks": "Релевантный контент не найден. Попробуйте перефразировать вопрос.",
        "sources_header": "Источники:",

        # ── Export ───────────────────────────────────────────────────────────
        "generating_summary": "\u270d\ufe0f Генерирую резюме для экспорта\u2026",
        "export_failed": "Ошибка экспорта: {err}",

        # ── PDF download ─────────────────────────────────────────────────────
        "downloading_pdf": "\U0001f4e5 Скачиваю оригинальный PDF\u2026",
        "no_pdf": "Оригинальный PDF недоступен для этого источника.",
        "pdf_failed": "Не удалось скачать PDF. Попробуйте открыть ссылку напрямую.",

        # ── BibTeX ───────────────────────────────────────────────────────────
        "bibtex_title": "Цитата BibTeX",

        # ── Errors ───────────────────────────────────────────────────────────
        "error": "Ошибка: {err}",
    },
}


def t(key: str, lang: str = "en", **kwargs) -> str:
    text = _S.get(lang, _S["en"]).get(key) or _S["en"].get(key, key)
    return text.format(**kwargs) if kwargs else text
