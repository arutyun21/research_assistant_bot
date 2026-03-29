from dataclasses import dataclass, field
from html import escape


@dataclass
class Article:
    title: str
    url: str
    source: str  # 'arxiv', 'pubmed', 'semantic_scholar', 'news'
    abstract: str = ""
    authors: list[str] = field(default_factory=list)
    published: str = ""
    article_id: str = ""  # source-specific ID used for content fetching
    full_text_likely: bool = False  # whether full text (not just abstract) is expected

    SOURCE_LABELS = {
        "arxiv": "arXiv",
        "pubmed": "PubMed",
        "semantic_scholar": "Semantic Scholar",
        "news": "News",
    }

    SOURCE_ICONS = {
        "arxiv": "\U0001f4d0",
        "pubmed": "\U0001f52c",
        "semantic_scholar": "\U0001f4da",
        "news": "\U0001f4f0",
    }

    def source_label(self) -> str:
        return self.SOURCE_LABELS.get(self.source, self.source.title())

    def source_icon(self) -> str:
        return self.SOURCE_ICONS.get(self.source, "\U0001f4c4")

    def short_authors(self) -> str:
        if not self.authors:
            return ""
        names = self.authors[:2]
        suffix = " et al." if len(self.authors) > 2 else ""
        return ", ".join(names) + suffix

    def year(self) -> str:
        return self.published[:4] if self.published and len(self.published) >= 4 else self.published

    def safe_title(self) -> str:
        return escape(self.title)

    def pdf_url(self) -> str:
        """Direct URL to the original PDF, if available."""
        if self.source == "arxiv":
            return f"https://arxiv.org/pdf/{self.article_id}"
        if self.source == "semantic_scholar" and self.url.lower().endswith(".pdf"):
            return self.url
        return ""
