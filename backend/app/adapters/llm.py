"""
Pluggable LLM adapter layer.
Switch providers via LLM_PROVIDER env var: groq | ollama | claude | openai
"""
from __future__ import annotations
import logging
from abc import ABC, abstractmethod
from typing import AsyncIterator
from app.config import settings

logger = logging.getLogger(__name__)


class LLMAdapter(ABC):
    @abstractmethod
    async def complete(self, prompt: str, system: str = "", max_tokens: int = 2048) -> str: ...

    @abstractmethod
    async def stream(self, prompt: str, system: str = "", max_tokens: int = 2048) -> AsyncIterator[str]: ...

    @property
    @abstractmethod
    def model_name(self) -> str: ...


# ── Groq (OpenAI-compatible, free tier, recommended default) ─────────────────

class GroqAdapter(LLMAdapter):
    def __init__(self):
        from openai import AsyncOpenAI
        if not settings.GROQ_API_KEY:
            raise ValueError("GROQ_API_KEY is not set in .env")
        self._client = AsyncOpenAI(
            api_key=settings.GROQ_API_KEY,
            base_url="https://api.groq.com/openai/v1",
        )
        self._model = settings.GROQ_MODEL

    @property
    def model_name(self):
        return f"groq/{self._model}"

    async def complete(self, prompt: str, system: str = "", max_tokens: int = 2048) -> str:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        resp = await self._client.chat.completions.create(
            model=self._model, messages=messages, max_tokens=max_tokens
        )
        return resp.choices[0].message.content

    async def stream(self, prompt: str, system: str = "", max_tokens: int = 2048) -> AsyncIterator[str]:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        stream = await self._client.chat.completions.create(
            model=self._model, messages=messages, max_tokens=max_tokens, stream=True
        )
        async for chunk in stream:
            delta = chunk.choices[0].delta.content
            if delta:
                yield delta


# ── Ollama (local, fully offline) ────────────────────────────────────────────

class OllamaAdapter(LLMAdapter):
    def __init__(self):
        self._base = settings.OLLAMA_BASE_URL
        self._model = settings.OLLAMA_MODEL

    @property
    def model_name(self):
        return f"ollama/{self._model}"

    async def complete(self, prompt: str, system: str = "", max_tokens: int = 2048) -> str:
        import httpx
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        async with httpx.AsyncClient(timeout=120) as client:
            resp = await client.post(
                f"{self._base}/api/chat",
                json={"model": self._model, "messages": messages, "stream": False,
                      "options": {"num_predict": max_tokens}},
            )
            resp.raise_for_status()
            return resp.json()["message"]["content"]

    async def stream(self, prompt: str, system: str = "", max_tokens: int = 2048) -> AsyncIterator[str]:
        import httpx, json as _json
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        async with httpx.AsyncClient(timeout=300) as client:
            async with client.stream(
                "POST", f"{self._base}/api/chat",
                json={"model": self._model, "messages": messages, "stream": True,
                      "options": {"num_predict": max_tokens}},
            ) as resp:
                async for line in resp.aiter_lines():
                    if line:
                        try:
                            data = _json.loads(line)
                            if chunk := data.get("message", {}).get("content", ""):
                                yield chunk
                        except Exception:
                            pass


# ── Claude ───────────────────────────────────────────────────────────────────

class ClaudeAdapter(LLMAdapter):
    def __init__(self):
        import anthropic
        self._client = anthropic.AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)
        self._model = settings.CLAUDE_MODEL

    @property
    def model_name(self):
        return f"claude/{self._model}"

    async def complete(self, prompt: str, system: str = "", max_tokens: int = 2048) -> str:
        kwargs = {"model": self._model, "max_tokens": max_tokens,
                  "messages": [{"role": "user", "content": prompt}]}
        if system:
            kwargs["system"] = system
        msg = await self._client.messages.create(**kwargs)
        return msg.content[0].text

    async def stream(self, prompt: str, system: str = "", max_tokens: int = 2048) -> AsyncIterator[str]:
        kwargs = {"model": self._model, "max_tokens": max_tokens,
                  "messages": [{"role": "user", "content": prompt}]}
        if system:
            kwargs["system"] = system
        async with self._client.messages.stream(**kwargs) as s:
            async for text in s.text_stream:
                yield text


# ── OpenAI ───────────────────────────────────────────────────────────────────

class OpenAIAdapter(LLMAdapter):
    def __init__(self):
        from openai import AsyncOpenAI
        self._client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
        self._model = settings.OPENAI_MODEL

    @property
    def model_name(self):
        return f"openai/{self._model}"

    async def complete(self, prompt: str, system: str = "", max_tokens: int = 2048) -> str:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        resp = await self._client.chat.completions.create(
            model=self._model, messages=messages, max_tokens=max_tokens
        )
        return resp.choices[0].message.content

    async def stream(self, prompt: str, system: str = "", max_tokens: int = 2048) -> AsyncIterator[str]:
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        stream = await self._client.chat.completions.create(
            model=self._model, messages=messages, max_tokens=max_tokens, stream=True
        )
        async for chunk in stream:
            if chunk.choices[0].delta.content:
                yield chunk.choices[0].delta.content


# ── Factory ──────────────────────────────────────────────────────────────────

_adapter: LLMAdapter | None = None


def get_llm_adapter() -> LLMAdapter:
    global _adapter
    if _adapter is not None:
        return _adapter

    provider = settings.LLM_PROVIDER.lower()
    logger.info(f"Initializing LLM adapter: {provider}")

    if provider == "groq":
        _adapter = GroqAdapter()
    elif provider == "claude":
        _adapter = ClaudeAdapter()
    elif provider == "openai":
        _adapter = OpenAIAdapter()
    elif provider == "ollama":
        _adapter = OllamaAdapter()
    else:
        logger.warning(f"Unknown LLM_PROVIDER '{provider}', defaulting to Groq")
        _adapter = GroqAdapter()

    logger.info(f"✅ LLM adapter ready: {_adapter.model_name}")
    return _adapter
