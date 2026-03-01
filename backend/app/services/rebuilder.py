"""
Document Rebuilder — reconstruct edited sections into PDF, Markdown, or DOCX.

PDF strategy:
  1. Build styled HTML from sections (with all edits applied)
  2. Convert to PDF via weasyprint (proper CSS, fonts, layout)
  3. Falls back to fpdf2 if weasyprint not installed

DOCX strategy:
  Uses python-docx with proper heading styles, numbered lists,
  bullet detection, and paragraph spacing — matches Word defaults.
"""
import logging
import re
import tempfile
from pathlib import Path
from typing import List, Dict, Optional

from app.schemas.models import Section
from app.services.structurer import flatten_sections

logger = logging.getLogger(__name__)


# ── Helpers ───────────────────────────────────────────────────────────────────

def _get_content(section: Section, edits: Dict[str, str]) -> str:
    return edits.get(section.id, section.content or "").strip()


def _is_bullet(line: str) -> bool:
    return bool(re.match(r'^[\•\●\-\*\u2022]\s+', line.strip()))


def _is_numbered(line: str) -> bool:
    return bool(re.match(r'^\d+[\.\)]\s+', line.strip()))


def _strip_bullet(line: str) -> str:
    return re.sub(r'^[\•\●\-\*\u2022]\s+', '', line.strip())


def _strip_number(line: str) -> str:
    return re.sub(r'^\d+[\.\)]\s+', '', line.strip())


# ── Markdown ──────────────────────────────────────────────────────────────────

def rebuild_markdown(
    doc_id: str,
    sections: List[Section],
    title: str,
    edited_sections: Optional[Dict[str, str]] = None,
) -> bytes:
    edits = edited_sections or {}
    lines = [f"# {title}\n"]

    def render(section: Section):
        prefix = "#" * min(section.level + 1, 6)
        lines.append(f"\n{prefix} {section.title}\n")
        content = _get_content(section, edits)
        if content:
            lines.append(content + "\n")
        for child in section.children:
            render(child)

    for s in sections:
        render(s)
    return "\n".join(lines).encode("utf-8")


# ── DOCX ──────────────────────────────────────────────────────────────────────

def rebuild_docx(
    doc_id: str,
    sections: List[Section],
    title: str,
    edited_sections: Optional[Dict[str, str]] = None,
) -> bytes:
    from docx import Document as DocxDocument
    from docx.shared import Pt, RGBColor, Inches
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    edits = edited_sections or {}
    doc = DocxDocument()

    # Page margins
    for section in doc.sections:
        section.top_margin = Inches(1)
        section.bottom_margin = Inches(1)
        section.left_margin = Inches(1.25)
        section.right_margin = Inches(1.25)

    # Document title
    title_para = doc.add_paragraph()
    title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = title_para.add_run(title)
    run.bold = True
    run.font.size = Pt(20)
    run.font.color.rgb = RGBColor(0x1a, 0x56, 0xdb)
    doc.add_paragraph()  # spacer

    def add_content(text: str):
        """Parse content and add as proper paragraphs / bullet / numbered lists."""
        paragraphs = text.split("\n\n")
        for para_text in paragraphs:
            para_text = para_text.strip()
            if not para_text:
                continue
            lines = para_text.split("\n")
            if all(_is_bullet(l) for l in lines if l.strip()):
                # Bullet list
                for line in lines:
                    if line.strip():
                        p = doc.add_paragraph(style="List Bullet")
                        p.add_run(_strip_bullet(line))
            elif all(_is_numbered(l) for l in lines if l.strip()):
                # Numbered list
                for line in lines:
                    if line.strip():
                        p = doc.add_paragraph(style="List Number")
                        p.add_run(_strip_number(line))
            elif any(_is_bullet(l) for l in lines):
                # Mixed — treat bullet lines as bullets, rest as paragraphs
                for line in lines:
                    if not line.strip():
                        continue
                    if _is_bullet(line):
                        p = doc.add_paragraph(style="List Bullet")
                        p.add_run(_strip_bullet(line))
                    else:
                        doc.add_paragraph(line.strip())
            else:
                # Regular paragraph (join multi-line into one)
                combined = " ".join(l.strip() for l in lines if l.strip())
                doc.add_paragraph(combined)

    def render_section(section: Section, depth: int = 0):
        level = min(section.level, 9)
        doc.add_heading(section.title, level=level)
        content = _get_content(section, edits)
        if content:
            add_content(content)
        for child in section.children:
            render_section(child, depth + 1)

    for s in sections:
        render_section(s)

    with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as f:
        doc.save(f.name)
        return Path(f.name).read_bytes()


# ── PDF via HTML → weasyprint ─────────────────────────────────────────────────

def _sections_to_html(sections: List[Section], title: str, edits: Dict[str, str]) -> str:
    """Convert section tree to styled HTML that weasyprint will render nicely."""

    def escape(text: str) -> str:
        return (text
                .replace("&", "&amp;")
                .replace("<", "&lt;")
                .replace(">", "&gt;")
                .replace('"', "&quot;"))

    def content_to_html(text: str) -> str:
        if not text.strip():
            return ""
        html_parts = []
        paragraphs = text.split("\n\n")
        for para in paragraphs:
            para = para.strip()
            if not para:
                continue
            lines = [l for l in para.split("\n") if l.strip()]

            if all(_is_bullet(l) for l in lines):
                items = "".join(f"<li>{escape(_strip_bullet(l))}</li>" for l in lines)
                html_parts.append(f"<ul>{items}</ul>")
            elif all(_is_numbered(l) for l in lines):
                items = "".join(f"<li>{escape(_strip_number(l))}</li>" for l in lines)
                html_parts.append(f"<ol>{items}</ol>")
            elif any(_is_bullet(l) for l in lines):
                # Mixed content
                for line in lines:
                    if _is_bullet(line):
                        html_parts.append(f"<ul><li>{escape(_strip_bullet(line))}</li></ul>")
                    else:
                        html_parts.append(f"<p>{escape(line)}</p>")
            else:
                combined = " ".join(escape(l) for l in lines)
                html_parts.append(f"<p>{combined}</p>")
        return "\n".join(html_parts)

    def render_section(section: Section) -> str:
        tag = f"h{min(section.level + 1, 6)}"
        html = f"<{tag}>{escape(section.title)}</{tag}>\n"
        content = _get_content(section, edits)
        if content:
            html += content_to_html(content) + "\n"
        for child in section.children:
            html += render_section(child)
        return html

    body = "".join(render_section(s) for s in sections)

    css = """
    @page {
        margin: 2.5cm 2.8cm;
        @bottom-center {
            content: counter(page) " / " counter(pages);
            font-size: 9pt;
            color: #999;
        }
    }
    body {
        font-family: "Calibri", "Segoe UI", Arial, sans-serif;
        font-size: 11pt;
        line-height: 1.6;
        color: #1a1a1a;
    }
    h1.doc-title {
        font-size: 20pt;
        font-weight: 700;
        color: #1a56db;
        text-align: center;
        margin-bottom: 8pt;
        border-bottom: 2px solid #1a56db;
        padding-bottom: 8pt;
        page-break-after: avoid;
    }
    h2 {
        font-size: 15pt;
        font-weight: 700;
        color: #1e3a5f;
        margin-top: 18pt;
        margin-bottom: 6pt;
        border-bottom: 1px solid #d1d5db;
        padding-bottom: 3pt;
        page-break-after: avoid;
    }
    h3 {
        font-size: 13pt;
        font-weight: 600;
        color: #2d4a6b;
        margin-top: 14pt;
        margin-bottom: 4pt;
        page-break-after: avoid;
    }
    h4, h5, h6 {
        font-size: 11.5pt;
        font-weight: 600;
        color: #374151;
        margin-top: 10pt;
        margin-bottom: 3pt;
        page-break-after: avoid;
    }
    p {
        margin: 0 0 7pt 0;
        text-align: justify;
        orphans: 2;
        widows: 2;
    }
    ul, ol {
        margin: 4pt 0 8pt 0;
        padding-left: 20pt;
    }
    li {
        margin-bottom: 3pt;
        line-height: 1.5;
    }
    ul li { list-style-type: disc; }
    ul ul li { list-style-type: circle; }
    .section-block {
        margin-bottom: 12pt;
    }
    """

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>{css}</style>
</head>
<body>
<h1 class="doc-title">{escape(title)}</h1>
{body}
</body>
</html>"""


def rebuild_pdf(
    doc_id: str,
    sections: List[Section],
    title: str,
    edited_sections: Optional[Dict[str, str]] = None,
) -> bytes:
    edits = edited_sections or {}
    html = _sections_to_html(sections, title, edits)

    # Try xhtml2pdf first (pure Python, no system deps, works on Windows)
    try:
        from xhtml2pdf import pisa
        import io
        buf = io.BytesIO()
        result = pisa.CreatePDF(html.encode("utf-8"), dest=buf, encoding="utf-8")
        if not result.err:
            pdf_bytes = buf.getvalue()
            logger.info(f"PDF generated via xhtml2pdf ({len(pdf_bytes):,} bytes)")
            return pdf_bytes
        logger.warning(f"xhtml2pdf error: {result.err} — falling back to fpdf2")
    except ImportError:
        logger.warning("xhtml2pdf not installed — run: pip install xhtml2pdf")
    except Exception as e:
        logger.warning(f"xhtml2pdf failed: {e} — falling back to fpdf2")

    # Fallback: fpdf2
    try:
        from fpdf import FPDF
        pdf = FPDF()
        pdf.add_page()
        pdf.set_auto_page_break(auto=True, margin=20)

        pdf.set_font("Helvetica", "B", 18)
        pdf.multi_cell(0, 10, title, align="C")
        pdf.ln(8)

        def add_section(section: Section):
            sizes = {1: 15, 2: 13, 3: 12}
            pdf.set_font("Helvetica", "B", sizes.get(section.level, 11))
            pdf.multi_cell(0, 8, section.title)
            pdf.ln(2)
            content = _get_content(section, edits)
            if content:
                pdf.set_font("Helvetica", "", 11)
                for para in content.split("\n\n"):
                    para = para.strip()
                    if para:
                        safe = para.encode("latin-1", "replace").decode("latin-1")
                        pdf.multi_cell(0, 6, safe)
                        pdf.ln(3)
            pdf.ln(2)
            for child in section.children:
                add_section(child)

        for s in sections:
            add_section(s)

        return bytes(pdf.output())
    except Exception as e:
        logger.error(f"fpdf2 also failed: {e}")
        return rebuild_markdown(doc_id, sections, title, edits)