import json
import hashlib
import logging
import datetime
from typing import Any, Optional
from app.config import settings

logger = logging.getLogger(__name__)

_redis_client = None
_redis_unavailable = False
_in_memory_cache: dict = {}


class _SafeEncoder(json.JSONEncoder):
    """Handles datetime, date, and any other non-serializable types."""
    def default(self, obj):
        if isinstance(obj, (datetime.datetime, datetime.date)):
            return obj.isoformat()
        try:
            return super().default(obj)
        except TypeError:
            return str(obj)


def _get_redis():
    global _redis_client, _redis_unavailable
    if not settings.REDIS_ENABLED or _redis_unavailable:
        return None
    if _redis_client is not None:
        return _redis_client
    try:
        import redis
        client = redis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=2,
            socket_timeout=2,
        )
        client.ping()
        _redis_client = client
        logger.info("✅ Redis connected")
    except Exception as e:
        # Log ONCE only — never spam on every call
        logger.warning(
            f"⚠️  Redis not available ({e}). "
            f"Running with in-memory cache — restart backend to retry Redis."
        )
        _redis_unavailable = True
        _redis_client = None
    return _redis_client


def make_key(prefix: str, data: str) -> str:
    h = hashlib.md5(data.encode()).hexdigest()
    return f"docint:{prefix}:{h}"


def cache_get(key: str) -> Optional[Any]:
    r = _get_redis()
    try:
        if r:
            val = r.get(key)
            return json.loads(val) if val else None
        return _in_memory_cache.get(key)
    except Exception:
        return None


def cache_set(key: str, value: Any, ttl: int = None) -> bool:
    ttl = ttl or settings.REDIS_TTL
    r = _get_redis()
    try:
        serialized = json.dumps(value, cls=_SafeEncoder)
        if r:
            r.setex(key, ttl, serialized)
        else:
            _in_memory_cache[key] = value
        return True
    except Exception as e:
        logger.debug(f"Cache set failed for key {key}: {e}")
        return False


def cache_delete(key: str) -> bool:
    r = _get_redis()
    try:
        if r:
            r.delete(key)
        else:
            _in_memory_cache.pop(key, None)
        return True
    except Exception:
        return False


def cache_invalidate_doc(doc_id: str):
    r = _get_redis()
    try:
        if r:
            keys = r.keys(f"docint:*{doc_id}*")
            if keys:
                r.delete(*keys)
        else:
            for k in [k for k in list(_in_memory_cache) if doc_id in k]:
                _in_memory_cache.pop(k, None)
    except Exception:
        pass
