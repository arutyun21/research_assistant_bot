"""
AI agent — works with Anthropic or OpenAI (whichever key is set).
answer_question() takes RAG chunks with metadata and formats citations.
"""
from config import ANTHROPIC_API_KEY, OPENAI_API_KEY

if not ANTHROPIC_API_KEY and not OPENAI_API_KEY:
    raise RuntimeError("Set ANTHROPIC_API_KEY or OPENAI_API_KEY in your .env file.")

_USE_ANTHROPIC = bool(ANTHROPIC_API_KEY)

if _USE_ANTHROPIC:
    import anthropic as _anthropic
    _client = _anthropic.AsyncAnthropic(api_key=ANTHROPIC_API_KEY)
    _MODEL = "claude-sonnet-4-6"
else:
    import openai as _openai
    _client = _openai.AsyncOpenAI(api_key=OPENAI_API_KEY)
    _MODEL = "gpt-4o"

_QA_SYSTEM = (
    "You are a research assistant. Answer the user's question based solely on the provided "
    "article sections. Use [N] inline citations to reference the source sections "
    "(e.g. 'The study found X [1] and demonstrated Y [2].'). "
    "Be precise and concise. If the answer is not covered in the provided sections, say so clearly."
)

_SUMMARY_SYSTEM = (
    "You are a research assistant. Summarize the provided article in a clear, structured format:\n"
    "<b>Main Topic</b> — what the article is about\n"
    "<b>Key Findings</b> — 3-5 main findings or arguments\n"
    "<b>Methods</b> — how the research was conducted (if applicable)\n"
    "<b>Conclusions</b> — main takeaways\n\n"
    "Use plain text with the HTML bold tags shown above. Keep it comprehensive but concise."
)

_LANG_INSTRUCTION = {
    "en": "",
    "ru": (
        "\n\nIMPORTANT: You MUST write your entire response in Russian (Русский язык). "
        "The source texts may be in English — that is fine, read them in English but respond in Russian."
    ),
}

MAX_CONTENT_CHARS = 60_000


async def _complete(system: str, messages: list[dict], max_tokens: int) -> str:
    if _USE_ANTHROPIC:
        response = await _client.messages.create(
            model=_MODEL,
            max_tokens=max_tokens,
            system=system,
            messages=messages,
        )
        return response.content[0].text
    else:
        openai_messages = [{"role": "system", "content": system}] + messages
        response = await _client.chat.completions.create(
            model=_MODEL,
            max_tokens=max_tokens,
            messages=openai_messages,
        )
        return response.choices[0].message.content


async def answer_question(
    question: str,
    chunks: list[dict],
    conversation_history: list[dict],
    language: str = "en",
) -> str:
    """
    Answer using RAG chunks. Each chunk has:
      text, article_title, article_url, source, position_label, chunk_index
    Returns raw answer text with [N] citation markers.
    """
    context_parts = [
        f"[{i + 1}] ({c['position_label']}) "
        f"From \"{c['article_title']}\" ({c['source']}):\n{c['text']}"
        for i, c in enumerate(chunks)
    ]
    context = "\n\n".join(context_parts)
    system = f"{_QA_SYSTEM}{_LANG_INSTRUCTION.get(language, '')}\n\nContext sections:\n{context}"
    messages = conversation_history + [{"role": "user", "content": question}]
    return await _complete(system, messages, max_tokens=1024)


async def summarize_article(article_title: str, article_content: str, language: str = "en") -> str:
    content = f"Article title: {article_title}\n\nContent:\n{article_content[:MAX_CONTENT_CHARS]}"
    system = f"{_SUMMARY_SYSTEM}{_LANG_INSTRUCTION.get(language, '')}"
    messages = [{"role": "user", "content": content}]
    return await _complete(system, messages, max_tokens=1500)


def active_provider() -> str:
    return f"Anthropic ({_MODEL})" if _USE_ANTHROPIC else f"OpenAI ({_MODEL})"
