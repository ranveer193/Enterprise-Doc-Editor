import logging
from pathlib import Path
from fastapi import APIRouter, UploadFile, File, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse, JSONResponse

from app.config import settings
from app.schemas.models import UploadResponse, ProcessingStatus
from app.services.store import register_doc, update_doc, list_docs, get_doc, delete_doc
from app.services.parser import parse_pdf
from app.services.structurer import structure_document
from app.services.rag import index_document, delete_doc_index
from app.utils.tasks import create_task, update_task, run_background_task, ProcessingStatus as PS
from app.schemas.models import ParsedDocument, TextBlock, TableBlock

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/documents", tags=["documents"])

MAX_SIZE = settings.MAX_FILE_SIZE_MB * 1024 * 1024
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".doc"}


def _ext(filename: str) -> str:
    return Path(filename).suffix.lower()


@router.post("/upload", response_model=UploadResponse)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
):
    ext = _ext(file.filename)
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(400, f"Unsupported file type '{ext}'. Supported: PDF, DOCX")

    content = await file.read()
    if len(content) > MAX_SIZE:
        raise HTTPException(413, f"File exceeds {settings.MAX_FILE_SIZE_MB}MB limit")

    task_id = create_task()
    doc_id = register_doc(file.filename, "", task_id=task_id)

    # Save with original extension preserved
    dest = Path(settings.UPLOAD_DIR) / f"{doc_id}{ext}"
    dest.write_bytes(content)
    update_doc(doc_id, filepath=str(dest))

    async def process():
        try:
            update_task(task_id, status=PS.processing, progress=0.1)

            # ── Parse based on file type ──────────────────────────────────
            if ext in (".docx", ".doc"):
                import asyncio
                from app.services.docx_parser import parse_docx_sync
                loop = asyncio.get_event_loop()
                raw = await loop.run_in_executor(None, parse_docx_sync, str(dest))
                parsed = ParsedDocument(
                    doc_id=doc_id,
                    filename=file.filename,
                    page_count=raw["metadata"].get("page_count", 1),
                    blocks=[TextBlock(**b) for b in raw["blocks"]],
                    tables=[TableBlock(**t) for t in raw["tables"]],
                    metadata=raw["metadata"],
                )
            else:
                parsed = await parse_pdf(doc_id, str(dest), file.filename)

            update_doc(doc_id, parsed=True)
            logger.info(f"[{doc_id}] Parsed ({ext}): {parsed.page_count} pages, {len(parsed.blocks)} blocks")

            # ── Structure ─────────────────────────────────────────────────
            update_task(task_id, progress=0.4)
            structure = structure_document(parsed)
            update_doc(doc_id, structure=structure.model_dump())
            logger.info(f"[{doc_id}] Structured: {len(structure.toc)} sections")

            # ── Index (RAG) ───────────────────────────────────────────────
            update_task(task_id, progress=0.6)
            chunk_count = await index_document(doc_id, structure.sections)
            update_doc(doc_id, indexed=True)
            logger.info(f"[{doc_id}] Indexed: {chunk_count} chunks")

            update_task(task_id, status=PS.completed, progress=1.0, result={
                "doc_id": doc_id,
                "page_count": parsed.page_count,
                "section_count": len(structure.toc),
                "chunk_count": chunk_count,
            })
        except Exception as e:
            logger.exception(f"[{doc_id}] Processing failed: {e}")
            update_task(task_id, status=PS.failed, error=str(e))
            raise

    background_tasks.add_task(run_background_task, task_id, process())

    return UploadResponse(
        doc_id=doc_id,
        filename=file.filename,
        task_id=task_id,
        status=ProcessingStatus.pending,
        message=f"{ext.upper()} uploaded, processing started",
    )


@router.get("/")
async def list_documents():
    return [
        {
            "doc_id": d.doc_id,
            "filename": d.filename,
            "parsed": d.parsed,
            "indexed": d.indexed,
            "task_id": d.task_id,
            "created_at": d.created_at.isoformat(),
        }
        for d in list_docs()
    ]


@router.get("/{doc_id}/structure")
async def get_structure(doc_id: str):
    doc = get_doc(doc_id)
    if not doc:
        raise HTTPException(404, "Document not found")
    if not doc.structure:
        task_info = {}
        if doc.task_id:
            from app.utils.tasks import get_task
            task = get_task(doc.task_id)
            if task:
                task_info = {"status": task.status, "progress": task.progress, "error": task.error}
        return JSONResponse(status_code=202, content={"processing": True, "task": task_info})
    return doc.structure


@router.get("/{doc_id}/pdf")
async def serve_original(doc_id: str):
    """Serve the original uploaded file for inline viewing."""
    doc = get_doc(doc_id)
    if not doc:
        raise HTTPException(404, "Document not found")
    path = Path(doc.filepath)
    if not path.exists():
        raise HTTPException(404, "File not found on disk")

    ext = path.suffix.lower()
    if ext == ".pdf":
        return FileResponse(str(path), media_type="application/pdf",
                            headers={"Content-Disposition": "inline"})
    elif ext in (".docx", ".doc"):
        # For DOCX, return the rebuilt PDF preview since browsers can't render docx
        from app.services.rebuilder import rebuild_pdf
        from app.schemas.models import DocumentStructure
        from fastapi.responses import Response
        structure = DocumentStructure(**doc.structure)
        data = rebuild_pdf(doc_id, structure.sections, structure.title, {})
        if isinstance(data, bytearray):
            data = bytes(data)
        return Response(data, media_type="application/pdf",
                        headers={"Content-Disposition": "inline"})
    raise HTTPException(400, "Unknown file type")


@router.delete("/{doc_id}")
async def delete_document(doc_id: str):
    doc = get_doc(doc_id)
    if not doc:
        raise HTTPException(404, "Document not found")
    Path(doc.filepath).unlink(missing_ok=True)
    delete_doc_index(doc_id)
    delete_doc(doc_id)
    return {"message": "Document deleted"}