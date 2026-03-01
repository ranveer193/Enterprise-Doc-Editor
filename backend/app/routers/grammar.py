from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.services.grammar import check_grammar, check_grammar_batch
from app.services.store import get_doc
from app.services.structurer import structure_document
from app.services.parser import parse_pdf
from app.schemas.models import GrammarResult

router = APIRouter(prefix="/grammar", tags=["grammar"])


class GrammarRequest(BaseModel):
    doc_id: str
    section_id: str
    text: str


@router.post("/check", response_model=GrammarResult)
async def check_section_grammar(req: GrammarRequest):
    result = await check_grammar(req.section_id, req.text)
    return result


@router.get("/document/{doc_id}")
async def check_document_grammar(doc_id: str):
    doc = get_doc(doc_id)
    if not doc or not doc.structure:
        raise HTTPException(404, "Document not found or not processed")

    from app.schemas.models import DocumentStructure, Section
    from app.services.structurer import flatten_sections

    structure = DocumentStructure(**doc.structure)
    flat = flatten_sections(structure.sections)

    section_texts = {
        s.id: s.content
        for s in flat
        if s.content.strip()
    }

    results = await check_grammar_batch(section_texts)
    return {sid: r.model_dump() for sid, r in results.items()}
