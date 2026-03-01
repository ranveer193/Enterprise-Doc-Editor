"""
Advanced PDF parsing service using PyMuPDF (fitz).
Extracts headings, subheadings, paragraphs, tables, page numbers.
"""
import uuid
import logging
import asyncio
from pathlib import Path
from typing import List, Dict, Any
import fitz  # PyMuPDF

from app.schemas.models import ParsedDocument, TextBlock, TableBlock, TableCell
from app.utils.cache import cache_get, cache_set, make_key

logger = logging.getLogger(__name__)

# Font-size thresholds for heading detection
H1_SIZE = 18.0
H2_SIZE = 14.0
H3_SIZE = 12.0
BODY_SIZE = 10.0

# Headings that are clearly not real headings (cover page noise)
NOISE_PATTERNS = {
    "in", "of", "and", "the", "a", "an", "to", "by", "for",
    "at", "on", "with", "from", "under", "supervision",
}


def _classify_block(span_sizes: List[float], is_bold: bool, text: str) -> str:
    """Heuristically classify a text block type with noise filtering."""
    if not span_sizes:
        return "paragraph"

    avg_size = sum(span_sizes) / len(span_sizes)
    word_count = len(text.split())
    char_count = len(text.strip())

    # Hard rules: too short or single common word → always paragraph
    if char_count < 4:
        return "paragraph"
    if word_count == 1 and text.strip().lower() in NOISE_PATTERNS:
        return "paragraph"
    # Single word that looks like a name fragment (e.g. "in", "of") → paragraph
    if word_count <= 2 and char_count < 8 and not text[0].isupper():
        return "paragraph"
    # Very long text can't be a heading
    if word_count > 25:
        return "paragraph"

    # Numbered section pattern: "1.", "1.1", "2.3.1" etc. — strong heading signal
    import re
    numbered = bool(re.match(r'^\d+(\.\d+)*\.?\s+\w', text.strip()))

    if avg_size >= H1_SIZE and word_count <= 15:
        return "heading1"
    if avg_size >= H2_SIZE and (is_bold or numbered or word_count <= 10):
        return "heading2"
    # H3: must be bold OR numbered, not just slightly large
    if avg_size >= H3_SIZE and word_count <= 8 and (is_bold or numbered):
        return "heading3"

    return "paragraph"


def _extract_tables(page: fitz.Page) -> List[TableBlock]:
    """Extract tables from a page using PyMuPDF's table finder."""
    tables = []
    try:
        tab_finder = page.find_tables()
        for tab in tab_finder.tables:
            cells: List[TableCell] = []
            for r_idx, row in enumerate(tab.extract()):
                for c_idx, cell_text in enumerate(row):
                    cells.append(TableCell(
                        row=r_idx,
                        col=c_idx,
                        text=str(cell_text or "").strip(),
                        is_header=(r_idx == 0),
                    ))
            tables.append(TableBlock(
                page=page.number + 1,
                rows=len(tab.extract()),
                cols=len(tab.extract()[0]) if tab.extract() else 0,
                cells=cells,
            ))
    except Exception as e:
        logger.debug(f"Table extraction on page {page.number + 1}: {e}")
    return tables


def _parse_pdf_sync(filepath: str) -> Dict[str, Any]:
    doc = fitz.open(filepath)
    blocks: List[TextBlock] = []
    tables: List[TableBlock] = []
    metadata = dict(doc.metadata)
    metadata["page_count"] = doc.page_count

    for page in doc:
        page_tables = _extract_tables(page)
        tables.extend(page_tables)

        # Get table bboxes to skip overlapping text
        table_bboxes = []
        try:
            for tab in page.find_tables().tables:
                table_bboxes.append(fitz.Rect(tab.bbox))
        except Exception:
            pass

        raw_blocks = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE)["blocks"]
        for b in raw_blocks:
            if b.get("type") != 0:  # only text blocks
                continue

            full_text = ""
            span_sizes = []
            is_bold = False
            bbox = b.get("bbox", [0, 0, 0, 0])

            # Skip if overlaps with a table
            b_rect = fitz.Rect(bbox)
            if any(b_rect.intersects(tr) for tr in table_bboxes):
                continue

            for line in b.get("lines", []):
                for span in line.get("spans", []):
                    text = span.get("text", "").strip()
                    if text:
                        full_text += text + " "
                        span_sizes.append(span.get("size", BODY_SIZE))
                        flags = span.get("flags", 0)
                        if flags & 2**4:  # bold flag
                            is_bold = True

            full_text = full_text.strip()
            if not full_text or len(full_text) < 2:
                continue

            block_type = _classify_block(span_sizes, is_bold, full_text)
            blocks.append(TextBlock(
                type=block_type,
                text=full_text,
                page=page.number + 1,
                bbox=list(bbox),
                font_size=round(max(span_sizes), 2) if span_sizes else None,
            ))

    doc.close()
    return {
        "blocks": [b.model_dump() for b in blocks],
        "tables": [t.model_dump() for t in tables],
        "metadata": metadata,
    }


async def parse_pdf(doc_id: str, filepath: str, filename: str) -> ParsedDocument:
    """Parse a PDF file asynchronously."""
    cache_key = make_key("parsed", doc_id)
    cached = cache_get(cache_key)
    if cached:
        logger.info(f"Cache hit for parsed doc {doc_id}")
        return ParsedDocument(**cached)

    logger.info(f"Parsing PDF: {filename}")
    loop = asyncio.get_event_loop()
    raw = await loop.run_in_executor(None, _parse_pdf_sync, filepath)

    result = ParsedDocument(
        doc_id=doc_id,
        filename=filename,
        page_count=raw["metadata"].get("page_count", 0),
        blocks=[TextBlock(**b) for b in raw["blocks"]],
        tables=[TableBlock(**t) for t in raw["tables"]],
        metadata=raw["metadata"],
    )

    cache_set(cache_key, result.model_dump(), ttl=7200)
    return result
