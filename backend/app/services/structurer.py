"""
Document Structuring Engine.
Builds section tree, TOC, and metadata from parsed blocks.
"""
import uuid
import logging
from typing import List, Dict, Any

from app.schemas.models import ParsedDocument, Section, DocumentStructure, TextBlock
from app.utils.cache import cache_get, cache_set, make_key

logger = logging.getLogger(__name__)

HEADING_TYPES = {"heading1", "heading2", "heading3"}


def _make_section_id() -> str:
    return str(uuid.uuid4())[:8]


def _build_section_tree(blocks: List[TextBlock]) -> List[Section]:
    """
    Convert flat list of blocks into hierarchical section tree.
    Filters noise: empty sections, duplicate titles, cover page fragments.
    """
    root_sections: List[Section] = []
    stack: List[Section] = []

    current_content: List[str] = []
    current_section: Section | None = None
    seen_titles: set = set()

    intro_content: List[str] = []
    first_heading_seen = False

    def _flush_content():
        nonlocal current_content, current_section
        if current_section and current_content:
            current_section.content = "\n\n".join(current_content).strip()
            current_section.word_count = len(current_section.content.split())
        current_content = []

    for block in blocks:
        if block.type in HEADING_TYPES:
            title = block.text.strip()
            title_key = title.lower().strip(".")

            if title_key in seen_titles:
                continue
            seen_titles.add(title_key)

            if not first_heading_seen:
                first_heading_seen = True
                if intro_content:
                    joined = "\n\n".join(intro_content).strip()
                    if len(joined.split()) > 30:
                        intro = Section(
                            id=_make_section_id(),
                            title="Preamble",
                            level=2,
                            content=joined,
                            page=1,
                            children=[],
                            word_count=len(joined.split()),
                        )
                        root_sections.append(intro)

            _flush_content()

            level = int(block.type[-1])
            section = Section(
                id=_make_section_id(),
                title=title,
                level=level,
                content="",
                page=block.page,
                children=[],
            )
            current_section = section

            while stack and stack[-1].level >= level:
                stack.pop()

            if stack:
                stack[-1].children.append(section)
            else:
                root_sections.append(section)

            stack.append(section)
        else:
            if not first_heading_seen:
                intro_content.append(block.text)
            else:
                current_content.append(block.text)

    _flush_content()

    def _prune(sections: List[Section]) -> List[Section]:
        pruned = []
        for s in sections:
            s.children = _prune(s.children)
            has_content = len(s.content.strip()) > 15
            has_children = len(s.children) > 0
            if has_content or has_children:
                pruned.append(s)
        return pruned

    return _prune(root_sections)


def _build_toc(sections: List[Section], depth: int = 0) -> List[Dict[str, Any]]:
    toc = []
    for s in sections:
        toc.append({
            "id": s.id,
            "title": s.title,
            "level": s.level,
            "page": s.page,
            "depth": depth,
        })
        if s.children:
            toc.extend(_build_toc(s.children, depth + 1))
    return toc


def structure_document(parsed: ParsedDocument) -> DocumentStructure:
    cache_key = make_key("structure", parsed.doc_id)
    cached = cache_get(cache_key)
    if cached:
        return DocumentStructure(**cached)

    sections = _build_section_tree(parsed.blocks)
    toc = _build_toc(sections)

    title = parsed.filename
    if sections and sections[0].level == 1:
        title = sections[0].title

    structure = DocumentStructure(
        doc_id=parsed.doc_id,
        title=title,
        toc=toc,
        sections=sections,
        metadata={
            **parsed.metadata,
            "table_count": len(parsed.tables),
            "section_count": len(toc),
        },
    )

    cache_set(cache_key, structure.model_dump(), ttl=7200)
    return structure


def flatten_sections(sections: List[Section]) -> List[Section]:
    flat = []
    for s in sections:
        flat.append(s)
        flat.extend(flatten_sections(s.children))
    return flat


def find_section(sections: List[Section], section_id: str) -> Section | None:
    for s in flatten_sections(sections):
        if s.id == section_id:
            return s
    return None
