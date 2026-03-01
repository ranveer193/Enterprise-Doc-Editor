from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from app.schemas.models import RebuildRequest, DocumentStructure
from app.services.store import get_doc
from app.services.rebuilder import rebuild_pdf, rebuild_markdown, rebuild_docx

router = APIRouter(prefix="/export", tags=["export"])

CONTENT_TYPES = {
    "pdf": "application/pdf",
    "markdown": "text/markdown; charset=utf-8",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
EXTENSIONS = {"pdf": ".pdf", "markdown": ".md", "docx": ".docx"}


@router.post("/rebuild")
async def rebuild(req: RebuildRequest):
    doc = get_doc(req.doc_id)
    if not doc or not doc.structure:
        raise HTTPException(404, "Document not found or not processed")

    if req.format not in ("pdf", "markdown", "docx"):
        raise HTTPException(400, "format must be pdf, markdown, or docx")

    structure = DocumentStructure(**doc.structure)
    edited = req.edited_sections or {}

    if req.format == "pdf":
        data = rebuild_pdf(req.doc_id, structure.sections, structure.title, edited)
    elif req.format == "markdown":
        data = rebuild_markdown(req.doc_id, structure.sections, structure.title, edited)
    else:
        data = rebuild_docx(req.doc_id, structure.sections, structure.title, edited)

    # fpdf2 returns bytearray, python-docx returns bytes — normalize to bytes
    if isinstance(data, bytearray):
        data = bytes(data)

    ext = EXTENSIONS[req.format]
    safe_name = doc.filename.rsplit(".", 1)[0] + ext
    ct = CONTENT_TYPES[req.format]

    return Response(
        content=data,
        media_type=ct,
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )


@router.post("/preview")
async def preview_pdf(req: RebuildRequest):
    """
    Same as rebuild but returns PDF inline (for iframe viewing).
    Always returns PDF regardless of format field.
    """
    doc = get_doc(req.doc_id)
    if not doc or not doc.structure:
        raise HTTPException(404, "Document not found or not processed")

    structure = DocumentStructure(**doc.structure)
    edited = req.edited_sections or {}

    data = rebuild_pdf(req.doc_id, structure.sections, structure.title, edited)
    if isinstance(data, bytearray):
        data = bytes(data)

    return Response(
        content=data,
        media_type="application/pdf",
        headers={"Content-Disposition": "inline"},
    )