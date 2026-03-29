import io
import asyncio
import logging
import aiohttp
import trafilatura

logger = logging.getLogger(__name__)

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    )
}


async def fetch_article_content(url: str, source: str, article_id: str = "") -> str:
    """Fetch the best available text for an article."""
    if source == "arxiv":
        return await _fetch_arxiv(article_id or url)
    if source == "semantic_scholar" and url.lower().endswith(".pdf"):
        return await _fetch_pdf(url)
    return await _fetch_web(url)


# ── arXiv ─────────────────────────────────────────────────────────────────────

async def _fetch_arxiv(article_id: str) -> str:
    # Normalize ID (strip URL prefix if present)
    if "arxiv.org" in article_id:
        article_id = article_id.split("/abs/")[-1].split("/")[-1]

    # 1. Try HTML version (available for papers ~2023+)
    content = await _fetch_web(f"https://arxiv.org/html/{article_id}")
    if content and len(content) > 500:
        logger.debug("arXiv HTML fetch succeeded for %s", article_id)
        return content

    # 2. Fall back to PDF extraction
    content = await _fetch_pdf(f"https://arxiv.org/pdf/{article_id}")
    if content and len(content) > 500:
        logger.debug("arXiv PDF fetch succeeded for %s", article_id)
        return content

    # 3. Last resort: abstract page only
    logger.debug("arXiv fallback to abstract page for %s", article_id)
    return await _fetch_web(f"https://arxiv.org/abs/{article_id}")


# ── PDF extraction ────────────────────────────────────────────────────────────

async def _fetch_pdf(url: str) -> str:
    if not url:
        return ""
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                url,
                headers=_HEADERS,
                timeout=aiohttp.ClientTimeout(total=40),
                allow_redirects=True,
            ) as resp:
                if resp.status != 200:
                    return ""
                content_type = resp.headers.get("Content-Type", "")
                # If the server actually returned HTML (e.g. redirect to abstract), use trafilatura
                if "html" in content_type:
                    html = await resp.text(errors="replace")
                    return trafilatura.extract(html, include_links=False, include_images=False) or ""
                pdf_bytes = await resp.read()

        return await asyncio.to_thread(_extract_pdf_text, pdf_bytes)
    except Exception:
        logger.debug("PDF fetch failed for %s", url)
        return ""


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    import pypdf
    try:
        reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
        pages = []
        for page in reader.pages[:60]:  # cap at 60 pages
            text = page.extract_text()
            if text:
                pages.append(text)
        return "\n\n".join(pages)
    except Exception:
        return ""


# ── Original PDF download ─────────────────────────────────────────────────────

async def download_pdf_bytes(url: str) -> bytes:
    """Download a PDF file and return raw bytes."""
    if not url:
        return b""
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                url,
                headers=_HEADERS,
                timeout=aiohttp.ClientTimeout(total=60),
                allow_redirects=True,
            ) as resp:
                if resp.status != 200:
                    return b""
                return await resp.read()
    except Exception:
        return b""


# ── Generic web ───────────────────────────────────────────────────────────────

async def _fetch_web(url: str) -> str:
    if not url:
        return ""
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(
                url,
                headers=_HEADERS,
                timeout=aiohttp.ClientTimeout(total=20),
                allow_redirects=True,
            ) as resp:
                if resp.status != 200:
                    return ""
                html = await resp.text(errors="replace")

        return trafilatura.extract(html, include_links=False, include_images=False) or ""
    except Exception:
        return ""
