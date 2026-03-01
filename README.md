# 🧠 Enterprise Document Intelligence System

A production-grade, modular, AI-powered document analysis and editing platform.

---

## System Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        Next.js Frontend                          │
│  TopBar | Sidebar | SectionEditor | QAPanel | UploadModal       │
└─────────────┬───────────────────────────────────────────────────┘
              │ HTTP / SSE Streaming
┌─────────────▼───────────────────────────────────────────────────┐
│                     FastAPI Backend                              │
│  /documents  /grammar  /editor  /rag  /export  /tasks           │
├─────────────────────────────────────────────────────────────────┤
│  Services Layer                                                   │
│  parser.py │ structurer.py │ grammar.py │ editor.py │ rag.py    │
├─────────────────────────────────────────────────────────────────┤
│  Adapters Layer (pluggable)                                      │
│  LLM: Ollama │ Claude │ OpenAI                                  │
│  Embeddings: Local (sentence-transformers) │ OpenAI             │
├──────────┬──────────┬──────────┬───────────────────────────────┤
│  Redis   │ ChromaDB │LanguageTool│     PyMuPDF                  │
│  Cache   │ Vectors  │ Grammar    │     PDF Parser               │
└──────────┴──────────┴──────────┴───────────────────────────────┘
```

### Key Design Decisions

**Pluggable LLM Adapter**: The `LLMAdapter` abstract base class defines a simple interface (`complete`, `stream`). Switching from Ollama to Claude takes a single env var change — no code changes needed.

**Free-first by default**: All core functionality works offline with Ollama + local embeddings + local ChromaDB + local LanguageTool. Cloud APIs are purely optional.

**Caching strategy**: Redis caches parsed documents, embeddings, grammar results, and LLM responses. A graceful in-memory fallback activates when Redis is unavailable, ensuring the system never fails due to cache issues.

**Background processing**: FastAPI's `BackgroundTasks` handles async processing (parse → structure → index) without blocking the upload response. A task status endpoint allows polling.

**RAG pipeline**: Documents are chunked at ~400 words with 50-word overlap to maximize semantic coherence. Embeddings are cached in Redis before writing to ChromaDB to avoid redundant computation.

---

## Local Development Setup

### Prerequisites
- Python 3.12+
- Node.js 18+
- Docker + Docker Compose
- (Optional) Ollama for local LLM

### 1. Start Infrastructure

```bash
docker compose up redis chromadb languagetool -d
```

### 2. Install Ollama and pull a model

```bash
# macOS/Linux
curl -fsSL https://ollama.ai/install.sh | sh
ollama pull llama3
```

### 3. Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env
# Edit .env if needed (defaults work for local dev)

uvicorn app.main:app --reload --port 8000
```

API docs: http://localhost:8000/docs

### 4. Frontend

```bash
cd frontend
npm install

cp .env.example .env.local
# NEXT_PUBLIC_API_URL=http://localhost:8000

npm run dev
```

App: http://localhost:3000

---

## Full Docker Compose (all services)

```bash
# Copy env files
cp backend/.env.example backend/.env

# Build and start everything
docker compose up --build

# Pull Ollama model (first time only)
docker compose exec ollama ollama pull llama3
```

Services:
- Frontend: http://localhost:3000
- API: http://localhost:8000
- API Docs: http://localhost:8000/docs
- ChromaDB: http://localhost:8001
- LanguageTool: http://localhost:8010
- Ollama: http://localhost:11434

---

## Deployment

### Backend on Render

1. Create a new **Web Service** on render.com
2. Connect your repo
3. Settings:
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 2`
   - **Root Directory**: `backend`
4. Add environment variables from `.env.example`
5. Add managed **Redis** and **PostgreSQL** (for production store)
6. Note: ChromaDB should be self-hosted (not on Render free tier) — use a VPS or Fly.io

### Backend on Fly.io

```bash
cd backend
fly launch --name doc-intelligence-api
fly secrets set LLM_PROVIDER=claude ANTHROPIC_API_KEY=sk-...
fly deploy

# Add Redis
fly redis create doc-intelligence-redis
fly secrets set REDIS_URL=$(fly redis status doc-intelligence-redis --json | jq -r .privateUrl)
```

### Frontend on Vercel

```bash
cd frontend
vercel --prod
```

Set environment variable:
```
NEXT_PUBLIC_API_URL=https://your-api.fly.dev
```

---

## How to Switch LLM Providers

Change one environment variable — no code changes needed:

```bash
# Local (free, default)
LLM_PROVIDER=ollama
OLLAMA_MODEL=llama3

# Claude (highest quality)
LLM_PROVIDER=claude
ANTHROPIC_API_KEY=sk-ant-...
CLAUDE_MODEL=claude-3-5-sonnet-20241022

# OpenAI
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o
```

The `get_llm_adapter()` factory in `adapters/llm.py` returns the correct adapter. All services consume the `LLMAdapter` interface, so the rest of the codebase is unaffected.

**Migration path** (Ollama → Claude in production):
1. Set `LLM_PROVIDER=claude` and `ANTHROPIC_API_KEY` in your deployment environment
2. Invalidate LLM response cache: `redis-cli FLUSHDB` or selectively delete `docint:rewrite:*` and `docint:qa:*` keys
3. Redeploy — done.

---

## Performance Optimizations

| Optimization | Implementation |
|---|---|
| Embedding cache | Redis caches embedding vectors keyed by text hash, avoiding recomputation |
| Deduplication | ChromaDB `get()` check before indexing prevents duplicate chunks |
| Batched embedding | Chunks are embedded in batches of 64 to maximize GPU/CPU throughput |
| Response cache | LLM responses cached by prompt hash (configurable TTL) |
| Lazy loading | Frontend loads section content on selection, not upfront |
| Async everywhere | All I/O uses `async/await`; PDF parsing offloaded to thread pool |
| GZip middleware | FastAPI compresses responses > 1KB automatically |
| Background tasks | Upload returns immediately; parse/index runs in background |
| Streaming | LLM responses stream token-by-token to UI via SSE |

---

## Scaling Strategy

### Horizontal Scaling (Current Architecture)

```
Load Balancer
    ├── FastAPI instance 1
    ├── FastAPI instance 2  ──→  Shared Redis (cache + task state)
    └── FastAPI instance N       Shared ChromaDB (read-heavy)
```

**To scale today**:
1. Run multiple FastAPI workers: `--workers 4`
2. Use Redis for task state (replace in-memory `_tasks` dict in `utils/tasks.py` with Redis-backed store)
3. Use managed ChromaDB or Weaviate for vector search
4. Use S3/GCS for file storage instead of local filesystem

### Celery for Heavy Processing (Scale-out)

Replace `BackgroundTasks` with Celery when you need:
- Parallel processing of many documents
- Distributed workers
- Task retry logic

```python
# tasks/celery_app.py
from celery import Celery
app = Celery('docint', broker=settings.REDIS_URL, backend=settings.REDIS_URL)

@app.task
def process_document_task(doc_id: str, filepath: str, filename: str):
    # Run parse → structure → index
    ...
```

### Database for Production

Replace in-memory `store.py` with PostgreSQL:
```python
# Using SQLAlchemy async
class Document(Base):
    __tablename__ = "documents"
    doc_id = Column(String, primary_key=True)
    filename = Column(String)
    filepath = Column(String)
    structure = Column(JSONB)
    ...
```

---

## Multi-User SaaS Migration

### What to add:

1. **Authentication**: Add Auth.js (frontend) + JWT middleware (backend)
   ```python
   # backend: FastAPI dependency
   async def get_current_user(token: str = Depends(oauth2_scheme)) -> User:
       ...
   ```

2. **Tenant isolation**: Prefix all ChromaDB collections and Redis keys with `user_id`
   ```python
   collection_name = f"user_{user_id}_doc_{doc_id}"
   ```

3. **Database**: Add `user_id` foreign key to `Document` table

4. **Storage**: Move uploads to S3 with per-user prefixes
   ```python
   s3_key = f"users/{user_id}/uploads/{doc_id}.pdf"
   ```

5. **Billing**: Add Stripe via `stripe` Python SDK; gate features by plan tier

6. **Rate limiting**: Add `slowapi` middleware to FastAPI

7. **Usage tracking**: Log LLM token usage per user for billing

---

## Security Considerations

| Risk | Mitigation |
|---|---|
| File upload abuse | Type validation (PDF only), size limit (50MB), virus scan integration point |
| Path traversal | Files stored by UUID, never user-supplied filename on disk |
| Prompt injection | System prompts are hardcoded; user input is clearly delimited in prompts |
| CORS | Explicit origin whitelist via `CORS_ORIGINS` env var |
| API keys | Never logged, stored only as env vars, never returned in API responses |
| DoS via large PDFs | 50MB limit; async processing prevents request timeout abuse |
| Secret management | Use Render/Fly secrets or AWS Secrets Manager in production |

**For production, also add**:
- Rate limiting per IP (`slowapi`)
- Request size limits at nginx/load balancer level
- PDF antivirus scan (ClamAV integration)
- Audit logging for all document access

---

## Environment Variables Reference

| Variable | Default | Description |
|---|---|---|
| `LLM_PROVIDER` | `ollama` | `ollama`, `claude`, or `openai` |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama server URL |
| `OLLAMA_MODEL` | `llama3` | Model to use |
| `ANTHROPIC_API_KEY` | — | Claude API key |
| `OPENAI_API_KEY` | — | OpenAI API key |
| `EMBEDDING_PROVIDER` | `local` | `local` or `openai` |
| `REDIS_URL` | `redis://localhost:6379` | Redis connection |
| `REDIS_ENABLED` | `true` | Disable to use in-memory fallback |
| `CHROMA_HOST` | `localhost` | ChromaDB host |
| `CHROMA_PORT` | `8001` | ChromaDB port |
| `LANGUAGETOOL_URL` | `http://localhost:8010/v2` | LanguageTool server |
| `MAX_FILE_SIZE_MB` | `50` | Upload size limit |
| `CORS_ORIGINS` | `["http://localhost:3000"]` | Allowed frontend origins |
