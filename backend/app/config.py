from pydantic_settings import BaseSettings
from typing import Optional
import os


class Settings(BaseSettings):
    # App
    APP_NAME: str = "Enterprise Document Intelligence"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    SECRET_KEY: str = "change-me-in-production"

    # File Upload
    MAX_FILE_SIZE_MB: int = 50
    UPLOAD_DIR: str = "./uploads"

    # LLM Provider: "groq" | "ollama" | "claude" | "openai"
    LLM_PROVIDER: str = "groq"

    # Groq (free, recommended)
    GROQ_API_KEY: Optional[str] = None
    GROQ_MODEL: str = "llama-3.3-70b-versatile"

    # Claude
    ANTHROPIC_API_KEY: Optional[str] = None
    CLAUDE_MODEL: str = "claude-3-5-sonnet-20241022"

    # OpenAI
    OPENAI_API_KEY: Optional[str] = None
    OPENAI_MODEL: str = "gpt-4o"

    # Embeddings: "local" | "openai"
    EMBEDDING_PROVIDER: str = "local"
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"

    # ChromaDB — always local persistent, no Docker needed
    CHROMA_PERSIST_DIR: str = "./chroma_data"

    # Redis — optional, in-memory fallback if unavailable
    REDIS_URL: str = "redis://localhost:6379"
    REDIS_TTL: int = 3600
    REDIS_ENABLED: bool = True

    # LanguageTool
    LANGUAGETOOL_URL: str = "http://localhost:8010/v2"

    # CORS
    CORS_ORIGINS: list = ["http://localhost:3000", "http://127.0.0.1:3000"]

    class Config:
        env_file = ".env"
        extra = "allow"


settings = Settings()

os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
os.makedirs(settings.CHROMA_PERSIST_DIR, exist_ok=True)

# Tell sentence-transformers to work offline after first download
# Prevents HuggingFace HTTP checks on every startup
if not settings.DEBUG:
    os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
    os.environ.setdefault("HF_DATASETS_OFFLINE", "1")

# Silence ChromaDB telemetry completely
os.environ["ANONYMIZED_TELEMETRY"] = "False"
os.environ["CHROMA_TELEMETRY"] = "False"
