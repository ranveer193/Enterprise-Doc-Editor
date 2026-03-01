"""
DOCX Parser — extract headings, paragraphs, and tables from .docx files.
Mirrors the same output format as the PDF parser so the rest of the
pipeline (structurer, RAG, editor) works identically.
"""
import logging
from typing import List, Dict, Any
from app.schemas.models import TextBlock, TableBlock, TableCell

logger = logging.getLogger(__name__)


def parse_docx_sync(filepath: str) -> Dict[str, Any]:
    from docx import Document
    from docx.shared import Pt
    import re

    doc = Document(filepath)
    blocks: List[TextBlock] = []
    tables: List[TableBlock] = []
    page_estimate = 1

    for i, para in enumerate(doc.paragraphs):
        text = para.text.strip()
        if not text:
            continue

        style_name = para.style.name.lower()

        # Determine block type from Word heading styles
        if "heading 1" in style_name:
            block_type = "heading1"
        elif "heading 2" in style_name:
            block_type = "heading2"
        elif "heading 3" in style_name or "heading 4" in style_name:
            block_type = "heading3"
        else:
            # Fallback: check font size of first run
            block_type = "paragraph"
            if para.runs:
                size = para.runs[0].font.size
                if size:
                    pt = size.pt
                    bold = para.runs[0].bold or False
                    wc = len(text.split())
                    if pt >= 18 and wc < 20:
                        block_type = "heading1"
                    elif pt >= 14 and (bold or wc < 15):
                        block_type = "heading2"
                    elif pt >= 12 and bold and wc < 12:
                        block_type = "heading3"

        # Rough page estimation: every ~40 paragraphs ≈ 1 page
        page = max(1, i // 40 + 1)
        page_estimate = max(page_estimate, page)

        blocks.append(TextBlock(
            type=block_type,
            text=text,
            page=page,
            bbox=[0, 0, 0, 0],
            font_size=None,
        ))

    # Extract tables
    for t_idx, table in enumerate(doc.tables):
        cells = []
        for r_idx, row in enumerate(table.rows):
            for c_idx, cell in enumerate(row.cells):
                cells.append(TableCell(
                    row=r_idx,
                    col=c_idx,
                    text=cell.text.strip(),
                    is_header=(r_idx == 0),
                ))
        tables.append(TableBlock(
            page=1,
            rows=len(table.rows),
            cols=len(table.columns),
            cells=cells,
        ))

    return {
        "blocks": [b.model_dump() for b in blocks],
        "tables": [t.model_dump() for t in tables],
        "metadata": {
            "page_count": page_estimate,
            "format": "docx",
        },
    }