from fastapi import APIRouter, HTTPException
from app.schemas.models import QuestionRequest, QuestionResponse, SearchRequest
from app.services.rag import semantic_search, answer_question

router = APIRouter(prefix="/rag", tags=["rag"])


@router.post("/search")
async def search(req: SearchRequest):
    results = await semantic_search(req.doc_id, req.query, req.top_k)
    return {"results": [r.model_dump() for r in results]}


@router.post("/ask", response_model=QuestionResponse)
async def ask(req: QuestionRequest):
    return await answer_question(req.doc_id, req.question, req.top_k)
