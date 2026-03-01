"""
AI Editing Engine — rewrite, summarize, tone adjust, expand sections.
"""
import logging
from typing import AsyncIterator
from app.adapters.llm import get_llm_adapter
from app.schemas.models import RewriteRequest, RewriteResponse, SummaryRequest, SummaryResponse
from app.utils.cache import cache_get, cache_set, make_key

logger = logging.getLogger(__name__)

TONE_DESCRIPTIONS = {
    "formal": "formal, precise, and authoritative",
    "academic": "scholarly, evidence-based, and rigorous",
    "business": "concise, action-oriented, and professional",
    "casual": "friendly, approachable, and conversational",
    "technical": "detailed, precise, with technical terminology",
}

SYSTEM_EDITOR = """You are an expert document editor and writer. 
You improve text while preserving the author's meaning.
Always return ONLY the rewritten text with no preamble, no explanation, no markdown formatting unless the original uses it."""


async def rewrite_section(req: RewriteRequest) -> RewriteResponse:
    llm = get_llm_adapter()
    cache_key = make_key("rewrite", f"{req.doc_id}:{req.section_id}:{req.tone}:{req.instruction[:50]}")
    cached = cache_get(cache_key)
    if cached:
        return RewriteResponse(**cached)

    tone_desc = TONE_DESCRIPTIONS.get(req.tone, "formal")
    prompt = f"""Rewrite the following text.

Instruction: {req.instruction}
Tone: {tone_desc}

Original text:
{req.section_id}

Return ONLY the rewritten text."""

    # We need the original content — caller must pass it via instruction or separately
    # (The router will embed the content in instruction)

    result = await llm.complete(prompt, system=SYSTEM_EDITOR)

    resp = RewriteResponse(
        section_id=req.section_id,
        original="",  # populated by caller
        rewritten=result.strip(),
        tone=req.tone,
        model_used=llm.model_name,
    )
    cache_set(cache_key, resp.model_dump(), ttl=1800)
    return resp


async def rewrite_section_with_content(
    doc_id: str,
    section_id: str,
    content: str,
    instruction: str,
    tone: str,
) -> RewriteResponse:
    llm = get_llm_adapter()

    cache_key = make_key("rewrite2", f"{section_id}:{tone}:{instruction[:40]}:{content[:80]}")
    cached = cache_get(cache_key)
    if cached:
        return RewriteResponse(**cached)

    tone_desc = TONE_DESCRIPTIONS.get(tone, "formal")
    prompt = f"""Rewrite the following text.

Task: {instruction}
Target tone: {tone_desc}

Text to rewrite:
---
{content}
---

Return ONLY the improved text, no commentary."""

    rewritten = await llm.complete(prompt, system=SYSTEM_EDITOR, max_tokens=3000)

    resp = RewriteResponse(
        section_id=section_id,
        original=content,
        rewritten=rewritten.strip(),
        tone=tone,
        model_used=llm.model_name,
    )
    cache_set(cache_key, resp.model_dump(), ttl=1800)
    return resp


async def stream_rewrite(
    content: str,
    instruction: str,
    tone: str,
) -> AsyncIterator[str]:
    llm = get_llm_adapter()
    tone_desc = TONE_DESCRIPTIONS.get(tone, "formal")
    prompt = f"""Rewrite the following text.

Task: {instruction}
Target tone: {tone_desc}

Text:
---
{content}
---

Return ONLY the improved text."""

    async for chunk in llm.stream(prompt, system=SYSTEM_EDITOR, max_tokens=3000):
        yield chunk


async def generate_executive_summary(req: SummaryRequest, full_text: str) -> SummaryResponse:
    llm = get_llm_adapter()

    cache_key = make_key("summary", f"{req.doc_id}:{req.max_words}")
    cached = cache_get(cache_key)
    if cached:
        return SummaryResponse(**cached)

    prompt = f"""Write an executive summary of this document in approximately {req.max_words} words.

Cover:
- Main purpose and scope
- Key findings or arguments
- Important conclusions or recommendations

Document content:
---
{full_text[:12000]}
---

Write the executive summary now:"""

    summary = await llm.complete(prompt, system=SYSTEM_EDITOR, max_tokens=req.max_words * 2)
    summary = summary.strip()

    resp = SummaryResponse(
        doc_id=req.doc_id,
        summary=summary,
        word_count=len(summary.split()),
    )
    cache_set(cache_key, resp.model_dump(), ttl=3600)
    return resp
