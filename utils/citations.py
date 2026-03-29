import re
from sources.base import Article


def bibtex(article: Article) -> str:
    first_author = ""
    if article.authors:
        parts = article.authors[0].strip().split()
        first_author = re.sub(r"[^a-zA-Z]", "", parts[-1]).lower()

    year = article.year() or "0000"
    title_slug = "".join(w.capitalize() for w in re.sub(r"[^a-zA-Z0-9\s]", "", article.title).split()[:2])
    key = f"{first_author}{year}{title_slug}"

    entry_type = "misc" if article.source in ("arxiv", "news") else "article"
    authors_bib = " and ".join(article.authors) if article.authors else "Unknown"

    lines = [
        f"@{entry_type}{{{key},",
        f"  title     = {{{article.title}}},",
        f"  author    = {{{authors_bib}}},",
    ]
    if article.year():
        lines.append(f"  year      = {{{article.year()}}},")
    if article.source == "arxiv":
        lines += [
            f"  eprint    = {{{article.article_id}}},",
            f"  archivePrefix = {{arXiv}},",
        ]
    elif article.source == "pubmed":
        lines += [
            f"  journal   = {{PubMed}},",
            f"  note      = {{PMID: {article.article_id}}},",
        ]
    else:
        lines.append(f"  journal   = {{{article.source_label()}}},")
    lines += [f"  url       = {{{article.url}}},", "}"]
    return "\n".join(lines)
