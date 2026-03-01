"""
RAG service — chunking, embedding, ChromaDB vector store, semantic search, Q&A.
"""
import logging
from typing import List, Dict, Any
from app.adapters.embeddings import get_embedding_adapter
from app.adapters.llm import get_llm_adapter
from app.schemas.models import SearchResult, QuestionResponse, Section
from app.services.structurer import flatten_sections
from app.utils.cache import cache_get, cache_set, make_key
from app.config import settings

logger = logging.getLogger(__name__)

CHUNK_SIZE = 400
CHUNK_OVERLAP = 50

_chroma_client = None
_collections: Dict[str, Any] = {}


def _get_chroma():
    """Always use local persistent ChromaDB — no HTTP attempt."""
    global _chroma_client
    if _chroma_client is None:
        import chromadb
        import chromadb.config
        # Disable telemetry to suppress posthog errors
        settings_obj = chromadb.config.Settings(anonymized_telemetry=False)
        _chroma_client = chromadb.PersistentClient(
            path=settings.CHROMA_PERSIST_DIR,
            settings=settings_obj,
        )
        logger.info(f"✅ ChromaDB local persistent at {settings.CHROMA_PERSIST_DIR}")
    return _chroma_client


def _get_collection(doc_id: str):
    if doc_id not in _collections:
        client = _get_chroma()
        collection_name = f"doc_{doc_id.replace('-', '_')}"
        _collections[doc_id] = client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
        )
    return _collections[doc_id]


def _chunk_text(text: str, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> List[str]:
    words = text.split()
    chunks = []
    start = 0
    while start < len(words):
        end = min(start + chunk_size, len(words))
        chunks.append(" ".join(words[start:end]))
        if end == len(words):
            break
        start += chunk_size - overlap
    return chunks


async def index_document(doc_id: str, sections: List[Section]) -> int:
    """Chunk, embed, and store all sections in ChromaDB."""
    import asyncio
    collection = _get_collection(doc_id)
    flat = flatten_sections(sections)
    embedder = get_embedding_adapter()

    # Build all chunks first
    all_docs, all_ids, all_metas = [], [], []
    for section in flat:
        if not section.content.strip():
            continue
        chunks = _chunk_text(section.content)
        for i, chunk in enumerate(chunks):
            chunk_id = f"{section.id}_chunk_{i}"
            all_docs.append(chunk)
            all_ids.append(chunk_id)
            all_metas.append({
                "section_id": section.id,
                "section_title": section.title,
                "page": section.page,
                "chunk_index": i,
            })

    if not all_docs:
        return 0

    # Check which chunks already exist (single batch call)
    try:
        existing = collection.get(ids=all_ids)
        existing_ids = set(existing["ids"])
    except Exception:
        existing_ids = set()

    new_docs, new_ids, new_metas = [], [], []
    for doc, cid, meta in zip(all_docs, all_ids, all_metas):
        if cid not in existing_ids:
            new_docs.append(doc)
            new_ids.append(cid)
            new_metas.append(meta)

    if not new_docs:
        logger.info(f"Doc {doc_id}: all {len(all_docs)} chunks already indexed")
        return 0

    logger.info(f"Doc {doc_id}: embedding {len(new_docs)} new chunks...")

    # Check cache for each chunk's embedding, collect misses
    cached_embs: Dict[str, List[float]] = {}
    miss_docs, miss_ids = [], []
    for doc, cid in zip(new_docs, new_ids):
        ck = make_key("emb", doc[:120])
        cached = cache_get(ck)
        if cached:
            cached_embs[cid] = cached
        else:
            miss_docs.append(doc)
            miss_ids.append(cid)

    # Embed all cache misses in ONE batch call (fast)
    if miss_docs:
        loop = asyncio.get_event_loop()
        miss_embeddings = await loop.run_in_executor(
            None, embedder.embed, miss_docs
        )
        for cid, doc, emb in zip(miss_ids, miss_docs, miss_embeddings):
            cached_embs[cid] = emb
            cache_set(make_key("emb", doc[:120]), emb, ttl=86400)

    # Assemble final embeddings in order
    final_embeddings = [cached_embs[cid] for cid in new_ids]

    # Write to ChromaDB in batches of 100
    BATCH = 100
    for i in range(0, len(new_docs), BATCH):
        collection.add(
            documents=new_docs[i:i+BATCH],
            embeddings=final_embeddings[i:i+BATCH],
            ids=new_ids[i:i+BATCH],
            metadatas=new_metas[i:i+BATCH],
        )

    logger.info(f"Doc {doc_id}: indexed {len(new_docs)} chunks ✅")
    return len(new_docs)


async def semantic_search(doc_id: str, query: str, top_k: int = 5) -> List[SearchResult]:
    cache_key = make_key("search", f"{doc_id}:{query}:{top_k}")
    cached = cache_get(cache_key)
    if cached:
        return [SearchResult(**r) for r in cached]

    collection = _get_collection(doc_id)
    count = collection.count()
    if count == 0:
        return []

    embedder = get_embedding_adapter()
    import asyncio
    loop = asyncio.get_event_loop()
    query_emb = await loop.run_in_executor(None, embedder.embed_one, query)

    results = collection.query(
        query_embeddings=[query_emb],
        n_results=min(top_k, count),
        include=["documents", "metadatas", "distances"],
    )

    output = []
    for doc, meta, dist in zip(
        results["documents"][0],
        results["metadatas"][0],
        results["distances"][0],
    ):
        output.append(SearchResult(
            section_id=meta.get("section_id", ""),
            section_title=meta.get("section_title", ""),
            content=doc,
            score=round(1 - dist, 4),
            page=meta.get("page", 0),
        ))

    cache_set(cache_key, [r.model_dump() for r in output], ttl=600)
    return output


async def answer_question(doc_id: str, question: str, top_k: int = 5) -> QuestionResponse:
    cache_key = make_key("qa", f"{doc_id}:{question[:80]}")
    cached = cache_get(cache_key)
    if cached:
        return QuestionResponse(**cached)

    search_results = await semantic_search(doc_id, question, top_k)

    if not search_results:
        return QuestionResponse(
            question=question,
            answer="This information is not covered in the provided document.",
            sources=[],
            model_used="none",
        )

    context = "\n\n---\n\n".join(
        f"[Section: {r.section_title}, Page {r.page}]\n{r.content}"
        for r in search_results
    )

    llm = get_llm_adapter()

    system = """You are a precise document Q&A assistant.
Your job is to directly answer the user's question using the provided context excerpts.
Rules:
- Give a direct, specific answer to the question asked
- Do NOT list sections or describe document structure
- Do NOT say "the document mentions" — just answer directly
- Be concise and factual
- If genuinely not in context, say "This is not covered in the document." """

    prompt = f"""Document excerpts:
{context}

Question: {question}

Answer directly and specifically:"""

    answer = await llm.complete(prompt, system=system, max_tokens=800)

    resp = QuestionResponse(
        question=question,
        answer=answer.strip(),
        sources=[r.model_dump() for r in search_results],
        model_used=llm.model_name,
    )
    cache_set(cache_key, resp.model_dump(), ttl=600)
    return resp


def delete_doc_index(doc_id: str):
    try:
        client = _get_chroma()
        collection_name = f"doc_{doc_id.replace('-', '_')}"
        client.delete_collection(collection_name)
        _collections.pop(doc_id, None)
    except Exception as e:
        logger.warning(f"Could not delete collection for {doc_id}: {e}")
