import aiohttp
from sources.base import Article

_SS_PAPER_URL = "https://api.semanticscholar.org/graph/v1/paper/{external_id}"
_SS_RECS_URL = "https://api.semanticscholar.org/recommendations/v1/papers/forpaper/{paper_id}"
_FIELDS = "title,authors,year,abstract,url,openAccessPdf,paperId"
_HEADERS = {"User-Agent": "ResearchAgentBot/1.0"}


async def fetch_related(article: Article, max_results: int = 10) -> list[Article]:
    paper_id = await _resolve_ss_id(article)

    if paper_id:
        results = await _get_recommendations(paper_id, max_results)
        if results:
            return results

    # Fallback: keyword search on Semantic Scholar
    from sources.semantic_scholar import search_semantic_scholar
    return await search_semantic_scholar(article.title[:80], max_results=max_results)


async def _resolve_ss_id(article: Article) -> str:
    if article.source == "semantic_scholar":
        return article.article_id

    if article.source == "arxiv":
        # Strip version suffix (e.g. 2301.12345v2 -> 2301.12345)
        base_id = article.article_id.split("v")[0]
        external_id = f"arXiv:{base_id}"
    elif article.source == "pubmed":
        external_id = f"PMID:{article.article_id}"
    else:
        return ""

    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                _SS_PAPER_URL.format(external_id=external_id),
                params={"fields": "paperId"},
                headers=_HEADERS,
                timeout=aiohttp.ClientTimeout(total=10),
            ) as resp:
                if resp.status != 200:
                    return ""
                data = await resp.json()
        return data.get("paperId", "")
    except Exception:
        return ""


async def _get_recommendations(paper_id: str, max_results: int) -> list[Article]:
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                _SS_RECS_URL.format(paper_id=paper_id),
                params={"fields": _FIELDS, "limit": max_results},
                headers=_HEADERS,
                timeout=aiohttp.ClientTimeout(total=15),
            ) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json()

        articles = []
        for paper in data.get("recommendedPapers", []):
            authors = [a.get("name", "") for a in paper.get("authors", [])[:5] if a.get("name")]
            pid = paper.get("paperId", "")
            open_access = paper.get("openAccessPdf") or {}
            url = open_access.get("url") or paper.get("url") or (
                f"https://www.semanticscholar.org/paper/{pid}" if pid else ""
            )
            articles.append(
                Article(
                    title=paper.get("title", ""),
                    url=url,
                    source="semantic_scholar",
                    abstract=paper.get("abstract") or "",
                    authors=authors,
                    published=str(paper.get("year") or ""),
                    article_id=pid,
                )
            )
        return articles
    except Exception:
        return []
