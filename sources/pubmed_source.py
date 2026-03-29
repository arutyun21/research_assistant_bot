import asyncio
import aiohttp
import xml.etree.ElementTree as ET
from .base import Article

ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
ESUMMARY_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
EFETCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"


async def search_pubmed(query: str, max_results: int = 5, api_key: str = "") -> list[Article]:
    try:
        async with aiohttp.ClientSession() as session:
            ids = await _search_ids(session, query, max_results, api_key)
            if not ids:
                return []

            summaries, abstracts = await asyncio.gather(
                _fetch_summaries(session, ids, api_key),
                _fetch_abstracts(session, ids, api_key),
            )

        articles = []
        for pmid in ids:
            info = summaries.get(pmid)
            if not info:
                continue
            authors = [a.get("name", "") for a in info.get("authors", [])[:5] if a.get("name")]
            articles.append(
                Article(
                    title=info.get("title", "").rstrip("."),
                    url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                    source="pubmed",
                    abstract=abstracts.get(pmid, ""),
                    authors=authors,
                    published=info.get("pubdate", ""),
                    article_id=pmid,
                    full_text_likely=False,  # PubMed shows abstract only; full text is paywalled
                )
            )
        return articles
    except Exception:
        return []


async def _search_ids(session: aiohttp.ClientSession, query: str, max_results: int, api_key: str) -> list[str]:
    params = {"db": "pubmed", "term": query, "retmax": max_results, "retmode": "json", "sort": "relevance"}
    if api_key:
        params["api_key"] = api_key
    async with session.get(ESEARCH_URL, params=params, timeout=aiohttp.ClientTimeout(total=15)) as resp:
        data = await resp.json()
    return data.get("esearchresult", {}).get("idlist", [])


async def _fetch_summaries(session: aiohttp.ClientSession, ids: list[str], api_key: str) -> dict:
    params = {"db": "pubmed", "id": ",".join(ids), "retmode": "json"}
    if api_key:
        params["api_key"] = api_key
    async with session.get(ESUMMARY_URL, params=params, timeout=aiohttp.ClientTimeout(total=15)) as resp:
        data = await resp.json()
    result = data.get("result", {})
    return {pmid: result[pmid] for pmid in ids if pmid in result}


async def _fetch_abstracts(session: aiohttp.ClientSession, ids: list[str], api_key: str) -> dict:
    params = {"db": "pubmed", "id": ",".join(ids), "rettype": "abstract", "retmode": "xml"}
    if api_key:
        params["api_key"] = api_key
    async with session.get(EFETCH_URL, params=params, timeout=aiohttp.ClientTimeout(total=15)) as resp:
        xml_text = await resp.text()

    abstracts = {}
    try:
        root = ET.fromstring(xml_text)
        for article in root.findall(".//PubmedArticle"):
            pmid_el = article.find(".//PMID")
            abstract_el = article.find(".//AbstractText")
            if pmid_el is not None:
                abstracts[pmid_el.text] = abstract_el.text if abstract_el is not None else ""
    except Exception:
        pass
    return abstracts
