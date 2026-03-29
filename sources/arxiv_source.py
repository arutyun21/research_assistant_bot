import asyncio
import arxiv
from .base import Article


async def search_arxiv(query: str, max_results: int = 5) -> list[Article]:
    def _search():
        client = arxiv.Client()
        search = arxiv.Search(
            query=query,
            max_results=max_results,
            sort_by=arxiv.SortCriterion.Relevance,
        )
        results = []
        for r in client.results(search):
            # Extract clean ID without version suffix for URL building
            entry_id = r.entry_id  # e.g. https://arxiv.org/abs/2301.12345v2
            clean_id = entry_id.split("/abs/")[-1]  # e.g. 2301.12345v2
            results.append(
                Article(
                    title=r.title,
                    url=entry_id,
                    source="arxiv",
                    abstract=r.summary,
                    authors=[str(a) for a in r.authors],
                    published=r.published.strftime("%Y-%m-%d") if r.published else "",
                    article_id=clean_id,
                    full_text_likely=True,  # HTML version available for most papers
                )
            )
        return results

    try:
        return await asyncio.to_thread(_search)
    except Exception:
        return []
