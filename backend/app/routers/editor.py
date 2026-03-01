from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import Optional

from app.services.editor import rewrite_section_with_content, stream_rewrite, generate_executive_summary
from app.services.store import get_doc
from app.schemas.models import SummaryRequest, SummaryResponse, ToneEnum
from app.services.structurer import flatten_sections
from app.schemas.models import DocumentStructure

router = APIRouter(prefix="/editor", tags=["editor"])


class RewriteBody(BaseModel):
    doc_id: str
    section_id: str
    content: str
    instruction: str = "Improve clarity and readability"
    tone: ToneEnum = ToneEnum.formal
    stream: bool = False


@router.post("/rewrite")
async def rewrite(body: RewriteBody):
    if body.stream:
        async def generator():
            async for chunk in stream_rewrite(body.content, body.instruction, body.tone):
                yield chunk
        return StreamingResponse(generator(), media_type="text/plain")

    result = await rewrite_section_with_content(
        body.doc_id, body.section_id, body.content, body.instruction, body.tone
    )
    return result


@router.post("/summary", response_model=SummaryResponse)
async def executive_summary(req: SummaryRequest):
    doc = get_doc(req.doc_id)
    if not doc or not doc.structure:
        raise HTTPException(404, "Document not found or not processed")

    structure = DocumentStructure(**doc.structure)
    flat = flatten_sections(structure.sections)
    full_text = "\n\n".join(
        f"{s.title}\n{s.content}" for s in flat if s.content
    )

    return await generate_executive_summary(req, full_text)


class StreamRewriteBody(BaseModel):
    content: str
    instruction: str
    tone: ToneEnum = ToneEnum.formal


@router.post("/stream-rewrite")
async def stream_rewrite_endpoint(body: StreamRewriteBody):
    async def generator():
        async for chunk in stream_rewrite(body.content, body.instruction, body.tone):
            yield chunk
    return StreamingResponse(generator(), media_type="text/plain")
