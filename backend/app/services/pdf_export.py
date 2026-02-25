"""PDF export service for converting markdown to PDF using fpdf2."""

import io
import logging
import os
import re
from typing import Optional

from fpdf import FPDF

logger = logging.getLogger(__name__)

# Paths to search for a Unicode-capable TTF font (CJK support)
_UNICODE_FONT_PATHS = [
    # Bundled font (preferred for production)
    os.path.join(os.path.dirname(__file__), "fonts", "NotoSansSC-Regular.ttf"),
    # macOS
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/System/Library/Fonts/STHeiti Light.ttc",
    # Linux / Docker
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]

_UNICODE_BOLD_PATHS = [
    os.path.join(os.path.dirname(__file__), "fonts", "NotoSansSC-Bold.ttf"),
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def _find_font(paths: list[str]) -> Optional[str]:
    for p in paths:
        if os.path.isfile(p):
            return p
    return None


def _has_non_latin(text: str) -> bool:
    """Check if text contains characters outside Latin-1 range."""
    try:
        text.encode("latin-1")
        return False
    except UnicodeEncodeError:
        return True


def _sanitize_for_latin(text: str) -> str:
    """Replace non-Latin-1 characters with '?' to prevent crashes."""
    return text.encode("latin-1", errors="replace").decode("latin-1")


class MarkdownPDF(FPDF):
    """Custom FPDF subclass for rendering markdown-converted HTML."""

    def __init__(self, title: str = "Document"):
        super().__init__()
        self.doc_title = title
        self.set_auto_page_break(auto=True, margin=25)
        self._unicode_available = False
        self._font_family = "Helvetica"
        self._mono_family = "Courier"
        self._setup_fonts()

    def _setup_fonts(self):
        """Try to load a Unicode font; fall back to built-in Helvetica."""
        regular = _find_font(_UNICODE_FONT_PATHS)
        bold = _find_font(_UNICODE_BOLD_PATHS)

        if regular:
            try:
                self.add_font("UniFont", "", regular, uni=True)
                if bold:
                    self.add_font("UniFont", "B", bold, uni=True)
                else:
                    # Use regular as bold fallback
                    self.add_font("UniFont", "B", regular, uni=True)
                self._unicode_available = True
                self._font_family = "UniFont"
                logger.debug(f"Loaded Unicode font: {regular}")
            except Exception as e:
                logger.warning(f"Failed to load Unicode font {regular}: {e}")

    def set_body_font(self, style: str = "", size: int = 10):
        self.set_font(self._font_family, style, size)

    def set_mono_font(self, style: str = "", size: int = 8):
        self.set_font(self._mono_family, style, size)

    def safe_text(self, text: str) -> str:
        """Sanitize text if Unicode font is not available."""
        if self._unicode_available:
            return text
        return _sanitize_for_latin(text)

    def header(self):
        pass

    def footer(self):
        self.set_y(-15)
        self.set_font(self._font_family, "I" if not self._unicode_available else "", 8)
        self.set_text_color(148, 163, 184)
        self.cell(0, 10, f"Page {self.page_no()}/{{nb}}", align="C")


def _strip_html_tags(html: str) -> str:
    """Remove HTML tags and decode common entities."""
    text = re.sub(r"<br\s*/?>", "\n", html)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("&amp;", "&")
    text = text.replace("&lt;", "<")
    text = text.replace("&gt;", ">")
    text = text.replace("&quot;", '"')
    text = text.replace("&#39;", "'")
    text = text.replace("&nbsp;", " ")
    return text


def markdown_to_pdf(
    content: str,
    title: Optional[str] = None,
    custom_css: Optional[str] = None,
) -> bytes:
    """Convert markdown content to PDF bytes using fpdf2."""
    doc_title = title or "Document"
    pdf = MarkdownPDF(title=doc_title)
    pdf.alias_nb_pages()
    pdf.add_page()
    pdf.set_margins(20, 20, 20)

    lines = content.split("\n")
    in_code_block = False
    code_buffer: list[str] = []

    for line in lines:
        # Code block toggle
        if line.strip().startswith("```"):
            if in_code_block:
                _render_code_block(pdf, "\n".join(code_buffer))
                code_buffer = []
                in_code_block = False
            else:
                in_code_block = True
            continue

        if in_code_block:
            code_buffer.append(line)
            continue

        stripped = line.strip()

        if not stripped:
            pdf.ln(4)
            continue

        # Headers
        if stripped.startswith("# "):
            _render_heading(pdf, stripped[2:], level=1)
        elif stripped.startswith("## "):
            _render_heading(pdf, stripped[3:], level=2)
        elif stripped.startswith("### "):
            _render_heading(pdf, stripped[4:], level=3)
        elif stripped.startswith("#### "):
            _render_heading(pdf, stripped[5:], level=4)
        elif stripped.startswith("- ") or stripped.startswith("* "):
            _render_bullet(pdf, stripped[2:])
        elif re.match(r"^\d+\.\s", stripped):
            match = re.match(r"^(\d+\.)\s(.+)", stripped)
            if match:
                _render_numbered(pdf, match.group(1), match.group(2))
        elif stripped.startswith("> "):
            _render_blockquote(pdf, stripped[2:])
        elif stripped == "---" or stripped == "***":
            _render_hr(pdf)
        else:
            _render_paragraph(pdf, stripped)

    # Flush any remaining code block
    if code_buffer:
        _render_code_block(pdf, "\n".join(code_buffer))

    return pdf.output()


def _render_heading(pdf: MarkdownPDF, text: str, level: int) -> None:
    sizes = {1: 20, 2: 16, 3: 13, 4: 11}
    size = sizes.get(level, 11)
    pdf.ln(4 if level > 1 else 2)
    pdf.set_body_font("B", size)
    pdf.set_text_color(15, 23, 42)
    text = _strip_html_tags(text)
    pdf.multi_cell(0, size * 0.6, pdf.safe_text(text))
    pdf.ln(3)


def _render_paragraph(pdf: MarkdownPDF, text: str) -> None:
    pdf.set_body_font("", 10)
    pdf.set_text_color(30, 41, 59)
    text = _strip_html_tags(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"\*(.+?)\*", r"\1", text)
    text = re.sub(r"`(.+?)`", r"\1", text)
    pdf.multi_cell(0, 6, pdf.safe_text(text))
    pdf.ln(2)


def _render_bullet(pdf: MarkdownPDF, text: str) -> None:
    pdf.set_body_font("", 10)
    pdf.set_text_color(30, 41, 59)
    text = _strip_html_tags(text)
    x = pdf.get_x()
    pdf.cell(8, 6, "-")
    pdf.multi_cell(0, 6, pdf.safe_text(text))
    pdf.set_x(x)


def _render_numbered(pdf: MarkdownPDF, num: str, text: str) -> None:
    pdf.set_body_font("", 10)
    pdf.set_text_color(30, 41, 59)
    text = _strip_html_tags(text)
    pdf.cell(10, 6, num)
    pdf.multi_cell(0, 6, pdf.safe_text(text))


def _render_blockquote(pdf: MarkdownPDF, text: str) -> None:
    pdf.set_body_font("", 10)
    pdf.set_text_color(71, 85, 105)
    text = _strip_html_tags(text)
    x = pdf.get_x()
    pdf.set_x(x + 8)
    pdf.multi_cell(0, 6, pdf.safe_text(text))
    pdf.set_x(x)
    pdf.ln(2)


def _render_code_block(pdf: MarkdownPDF, code: str) -> None:
    pdf.set_fill_color(241, 245, 249)
    pdf.set_mono_font("", 8)
    pdf.set_text_color(30, 41, 59)
    lines = code.split("\n")
    block_height = len(lines) * 4.5 + 6
    y = pdf.get_y()
    if y + block_height > pdf.h - 25:
        pdf.add_page()
    pdf.rect(pdf.l_margin, pdf.get_y(), pdf.w - pdf.l_margin - pdf.r_margin, block_height, "F")
    pdf.ln(3)
    for code_line in lines:
        pdf.set_x(pdf.l_margin + 4)
        pdf.cell(0, 4.5, pdf.safe_text(code_line[:120]))
        pdf.ln()
    pdf.ln(3)


def _render_hr(pdf: MarkdownPDF) -> None:
    pdf.ln(4)
    y = pdf.get_y()
    pdf.set_draw_color(226, 232, 240)
    pdf.line(pdf.l_margin, y, pdf.w - pdf.r_margin, y)
    pdf.ln(4)
