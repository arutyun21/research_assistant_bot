import os
import re
from fpdf import FPDF
from sources.base import Article

# DejaVu fonts ship with fonts-dejavu-core (installed in Docker).
# They support Cyrillic, Latin, Greek and most Unicode ranges.
_DEJAVU_DIR = "/usr/share/fonts/truetype/dejavu"
_DEJAVU_REGULAR = os.path.join(_DEJAVU_DIR, "DejaVuSans.ttf")
_DEJAVU_BOLD = os.path.join(_DEJAVU_DIR, "DejaVuSans-Bold.ttf")
_UNICODE_FONTS = os.path.exists(_DEJAVU_REGULAR) and os.path.exists(_DEJAVU_BOLD)


def _make_pdf() -> FPDF:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=15)
    if _UNICODE_FONTS:
        pdf.add_font("Unicode", "", _DEJAVU_REGULAR)
        pdf.add_font("Unicode", "B", _DEJAVU_BOLD)
    return pdf


def _font(pdf: FPDF, style: str = "", size: int = 10) -> None:
    """Set font — Unicode (DejaVu) if available, Helvetica otherwise."""
    if _UNICODE_FONTS:
        pdf.set_font("Unicode", style, size)
    else:
        pdf.set_font("Helvetica", style, size)


def _safe(text: str) -> str:
    """Only needed when Unicode fonts are unavailable (local dev without DejaVu)."""
    if _UNICODE_FONTS:
        return text
    return text.encode("latin-1", errors="replace").decode("latin-1")


# ── Markdown ──────────────────────────────────────────────────────────────────

def export_markdown(
    article: Article,
    content: str,
    is_full_text: bool,
    summary: str,
    qa_history: list[dict],
) -> str:
    lines = [
        f"# {article.title}",
        "",
        f"**Source:** {article.source_label()}  ",
        f"**Authors:** {', '.join(article.authors) or 'N/A'}  ",
        f"**Published:** {article.published or 'N/A'}  ",
        f"**URL:** {article.url}",
    ]

    if is_full_text:
        lines += ["", "## Full Article Text", "", content]
    else:
        if article.abstract:
            lines += ["", "## Abstract", "", article.abstract]
        if summary:
            clean = re.sub(r"<[^>]+>", "", summary).strip()
            lines += ["", "## AI Summary", "", clean]

    if qa_history:
        lines += ["", "## Q&A Session", ""]
        for msg in qa_history:
            role = "**You**" if msg["role"] == "user" else "**Assistant**"
            lines.append(f"{role}: {msg['content']}")
            lines.append("")

    return "\n".join(lines)


# ── PDF ───────────────────────────────────────────────────────────────────────

def export_pdf(
    article: Article,
    content: str,
    is_full_text: bool,
    summary: str,
    qa_history: list[dict],
) -> bytes:
    pdf = _make_pdf()
    pdf.add_page()

    # Title
    _font(pdf, "B", 16)
    pdf.multi_cell(0, 9, _safe(article.title))
    pdf.ln(3)

    # Metadata
    _font(pdf, "", 10)
    pdf.set_text_color(80, 80, 80)
    for line in [
        f"Source: {article.source_label()}",
        f"Authors: {', '.join(article.authors[:5]) or 'N/A'}",
        f"Published: {article.published or 'N/A'}",
        f"URL: {article.url}",
        f"Content: {'Full text' if is_full_text else 'Abstract + AI summary'}",
    ]:
        pdf.cell(0, 6, _safe(line), ln=True)
    pdf.set_text_color(0, 0, 0)
    pdf.ln(4)

    def section(title: str, body: str, max_chars: int = 80_000) -> None:
        _font(pdf, "B", 12)
        pdf.cell(0, 8, _safe(title), ln=True)
        _font(pdf, "", 10)
        pdf.multi_cell(0, 6, _safe(body.strip()[:max_chars]))
        pdf.ln(4)

    if is_full_text:
        section("Full Article Text", content)
    else:
        if article.abstract:
            section("Abstract", article.abstract, max_chars=3000)
        if summary:
            section("AI Summary", re.sub(r"<[^>]+>", "", summary))

    if qa_history:
        _font(pdf, "B", 12)
        pdf.cell(0, 8, _safe("Q&A Session"), ln=True)
        pdf.ln(2)
        for msg in qa_history:
            role = "You" if msg["role"] == "user" else "Assistant"
            _font(pdf, "B", 10)
            pdf.cell(0, 6, _safe(f"{role}:"), ln=True)
            _font(pdf, "", 10)
            pdf.multi_cell(0, 6, _safe(msg["content"][:1500]))
            pdf.ln(2)

    return bytes(pdf.output())
