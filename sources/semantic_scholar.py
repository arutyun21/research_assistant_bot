import aiohttp
from .base import Article

SS_SEARCH_URL = "https://api.semanticscholar.org/graph/v1/paper/search"
FIELDS = "title,authors,year,abstract,url,openAccessPdf,paperId"


async def search_semantic_scholar(query: str, max_results: int = 5) -> list[Article]:
    params = {"query": query, "limit": max_results, "fields": FIELDS}
    headers = {"User-Agent": "ResearchAgentBot/1.0"}

    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                SS_SEARCH_URL,
                params=params,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json()

        articles = []
        for paper in data.get("data", []):
            authors = [a.get("name", "") for a in paper.get("authors", [])[:5] if a.get("name")]
            paper_id = paper.get("paperId", "")

            open_access = paper.get("openAccessPdf") or {}
            url = open_access.get("url") or paper.get("url") or (
                f"https://www.semanticscholar.org/paper/{paper_id}" if paper_id else ""
            )

            articles.append(
                Article(
                    title=paper.get("title", ""),
                    url=url,
                    source="semantic_scholar",
                    abstract=paper.get("abstract") or "",
                    authors=authors,
                    published=str(paper.get("year") or ""),
                    article_id=paper_id,
                    full_text_likely=bool(open_access.get("url")),  # True only if open-access PDF exists
                )
            )
        return articles
    except Exception:
        return []
