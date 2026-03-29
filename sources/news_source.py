import asyncio
import aiohttp
import feedparser
from urllib.parse import quote
from .base import Article

GOOGLE_NEWS_RSS = "https://news.google.com/rss/search?q={query}&hl=en-US&gl=US&ceid=US:en"


async def search_news(query: str, max_results: int = 5) -> list[Article]:
    url = GOOGLE_NEWS_RSS.format(query=quote(query))
    headers = {"User-Agent": "Mozilla/5.0 (compatible; ResearchAgentBot/1.0)"}

    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url, headers=headers, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                if resp.status != 200:
                    return []
                content = await resp.read()

        feed = await asyncio.to_thread(feedparser.parse, content)

        articles = []
        for entry in feed.entries[:max_results]:
            published = ""
            if hasattr(entry, "published") and entry.published:
                published = entry.published[:10]

            title = entry.get("title", "")
            summary = entry.get("summary", "")
            # Strip HTML tags from summary
            if summary:
                import re
                summary = re.sub(r"<[^>]+>", "", summary)[:400]

            articles.append(
                Article(
                    title=title,
                    url=entry.get("link", ""),
                    source="news",
                    abstract=summary,
                    authors=[],
                    published=published,
                    article_id=entry.get("id", entry.get("link", "")),
                    full_text_likely=True,  # trafilatura can scrape most news sites
                )
            )
        return articles
    except Exception:
        return []
