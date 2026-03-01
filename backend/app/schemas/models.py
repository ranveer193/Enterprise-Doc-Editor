from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from enum import Enum
from datetime import datetime


class ToneEnum(str, Enum):
    formal = "formal"
    academic = "academic"
    business = "business"
    casual = "casual"
    technical = "technical"


class ProcessingStatus(str, Enum):
    pending = "pending"
    processing = "processing"
    completed = "completed"
    failed = "failed"


# ─── Document Parsing ────────────────────────────────────────────────────────

class TableCell(BaseModel):
    row: int
    col: int
    text: str
    is_header: bool = False


class TableBlock(BaseModel):
    page: int
    rows: int
    cols: int
    cells: List[TableCell]


class TextBlock(BaseModel):
    type: str  # heading1 | heading2 | heading3 | paragraph
    text: str
    page: int
    bbox: Optional[List[float]] = None
    font_size: Optional[float] = None


class ParsedDocument(BaseModel):
    doc_id: str
    filename: str
    page_count: int
    blocks: List[TextBlock]
    tables: List[TableBlock]
    metadata: Dict[str, Any]
    parsed_at: datetime = Field(default_factory=datetime.utcnow)


# ─── Document Structure ───────────────────────────────────────────────────────

class Section(BaseModel):
    id: str
    title: str
    level: int  # 1=H1, 2=H2, 3=H3
    content: str
    page: int
    children: List["Section"] = []
    word_count: int = 0


Section.model_rebuild()


class DocumentStructure(BaseModel):
    doc_id: str
    title: str
    toc: List[Dict[str, Any]]
    sections: List[Section]
    metadata: Dict[str, Any]
    created_at: datetime = Field(default_factory=datetime.utcnow)


# ─── Grammar ─────────────────────────────────────────────────────────────────

class GrammarMatch(BaseModel):
    offset: int
    length: int
    message: str
    rule_id: str
    replacements: List[str]
    context: str
    category: str


class GrammarResult(BaseModel):
    section_id: str
    matches: List[GrammarMatch]
    checked_at: datetime = Field(default_factory=datetime.utcnow)


# ─── AI Editing ───────────────────────────────────────────────────────────────

class RewriteRequest(BaseModel):
    doc_id: str
    section_id: str
    instruction: str
    tone: ToneEnum = ToneEnum.formal
    stream: bool = False


class RewriteResponse(BaseModel):
    section_id: str
    original: str
    rewritten: str
    tone: str
    model_used: str


class SummaryRequest(BaseModel):
    doc_id: str
    max_words: int = 300


class SummaryResponse(BaseModel):
    doc_id: str
    summary: str
    word_count: int


# ─── RAG / Q&A ────────────────────────────────────────────────────────────────

class QuestionRequest(BaseModel):
    doc_id: str
    question: str
    top_k: int = 5


class QuestionResponse(BaseModel):
    question: str
    answer: str
    sources: List[Dict[str, Any]]
    model_used: str


class SearchRequest(BaseModel):
    doc_id: str
    query: str
    top_k: int = 5


class SearchResult(BaseModel):
    section_id: str
    section_title: str
    content: str
    score: float
    page: int


# ─── Document Rebuild ─────────────────────────────────────────────────────────

class RebuildRequest(BaseModel):
    doc_id: str
    format: str  # pdf | markdown | docx
    edited_sections: Optional[Dict[str, str]] = None  # section_id -> new content


# ─── Task Status ──────────────────────────────────────────────────────────────

class TaskStatus(BaseModel):
    task_id: str
    status: ProcessingStatus
    progress: float = 0.0
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)


# ─── Upload Response ──────────────────────────────────────────────────────────

class UploadResponse(BaseModel):
    doc_id: str
    filename: str
    task_id: str
    status: ProcessingStatus
    message: str
