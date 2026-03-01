"""
Grammar & Style analysis using local LanguageTool server.
Falls back gracefully if server is unavailable.
"""
import logging
import httpx
import asyncio
from typing import List

from app.config import settings
from app.schemas.models import GrammarResult, GrammarMatch
from app.utils.cache import cache_get, cache_set, make_key

logger = logging.getLogger(__name__)

LANGUAGETOOL_URL = f"{settings.LANGUAGETOOL_URL}/check"


async def check_grammar(section_id: str, text: str) -> GrammarResult:
    """Check grammar/style for a section of text."""
    if not text.strip():
        return GrammarResult(section_id=section_id, matches=[])

    cache_key = make_key("grammar", f"{section_id}:{text[:100]}")
    cached = cache_get(cache_key)
    if cached:
        return GrammarResult(**cached)

    matches: List[GrammarMatch] = []
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                LANGUAGETOOL_URL,
                data={"text": text, "language": "en-US"},
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            resp.raise_for_status()
            data = resp.json()

            for m in data.get("matches", []):
                replacements = [r["value"] for r in m.get("replacements", [])[:5]]
                context = m.get("context", {})
                matches.append(GrammarMatch(
                    offset=m["offset"],
                    length=m["length"],
                    message=m["message"],
                    rule_id=m["rule"]["id"],
                    replacements=replacements,
                    context=f"{context.get('text', '')}",
                    category=m.get("rule", {}).get("category", {}).get("name", "Other"),
                ))
    except httpx.ConnectError:
        logger.warning("LanguageTool server not available — skipping grammar check")
    except Exception as e:
        logger.error(f"Grammar check failed: {e}")

    result = GrammarResult(section_id=section_id, matches=matches)
    cache_set(cache_key, result.model_dump(), ttl=1800)
    return result


async def check_grammar_batch(
    section_texts: dict[str, str]
) -> dict[str, GrammarResult]:
    """Check grammar for multiple sections concurrently."""
    tasks = [
        check_grammar(sid, text)
        for sid, text in section_texts.items()
    ]
    results = await asyncio.gather(*tasks)
    return {r.section_id: r for r in results}
