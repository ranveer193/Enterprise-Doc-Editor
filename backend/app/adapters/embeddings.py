"""
Embedding adapter — local (sentence-transformers) or OpenAI.
"""
from __future__ import annotations
import logging
from abc import ABC, abstractmethod
from typing import List
from app.config import settings

logger = logging.getLogger(__name__)


class EmbeddingAdapter(ABC):
    @abstractmethod
    def embed(self, texts: List[str]) -> List[List[float]]: ...

    @abstractmethod
    def embed_one(self, text: str) -> List[float]: ...


class LocalEmbeddingAdapter(EmbeddingAdapter):
    def __init__(self):
        from sentence_transformers import SentenceTransformer
        logger.info(f"Loading local embedding model: {settings.EMBEDDING_MODEL}")
        # local_files_only=True stops it pinging HuggingFace on every startup
        # Falls back to downloading if not cached yet
        try:
            self._model = SentenceTransformer(
                settings.EMBEDDING_MODEL,
                local_files_only=True,
            )
            logger.info("✅ Embedding model loaded from local cache")
        except Exception:
            logger.info("Downloading embedding model for first time...")
            self._model = SentenceTransformer(settings.EMBEDDING_MODEL)
            logger.info("✅ Embedding model downloaded and cached")

    def embed(self, texts: List[str]) -> List[List[float]]:
        return self._model.encode(
            texts,
            convert_to_numpy=True,
            show_progress_bar=len(texts) > 10,
            batch_size=64,
        ).tolist()

    def embed_one(self, text: str) -> List[float]:
        return self._model.encode(
            [text],
            convert_to_numpy=True,
            show_progress_bar=False,
        )[0].tolist()


class OpenAIEmbeddingAdapter(EmbeddingAdapter):
    def __init__(self):
        import openai
        self._client = openai.OpenAI(api_key=settings.OPENAI_API_KEY)
        self._model = "text-embedding-3-small"

    def embed(self, texts: List[str]) -> List[List[float]]:
        resp = self._client.embeddings.create(input=texts, model=self._model)
        return [d.embedding for d in resp.data]

    def embed_one(self, text: str) -> List[float]:
        return self.embed([text])[0]


_adapter: EmbeddingAdapter | None = None


def get_embedding_adapter() -> EmbeddingAdapter:
    global _adapter
    if _adapter is None:
        if settings.EMBEDDING_PROVIDER == "openai" and settings.OPENAI_API_KEY:
            _adapter = OpenAIEmbeddingAdapter()
        else:
            _adapter = LocalEmbeddingAdapter()
    return _adapter
