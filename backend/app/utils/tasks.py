import uuid
import asyncio
import logging
from datetime import datetime
from typing import Dict, Any, Callable, Coroutine
from app.schemas.models import TaskStatus, ProcessingStatus

logger = logging.getLogger(__name__)

# In-memory task store (use Redis for production multi-process setup)
_tasks: Dict[str, TaskStatus] = {}


def create_task(task_id: str = None) -> str:
    if task_id is None:
        task_id = str(uuid.uuid4())
    _tasks[task_id] = TaskStatus(
        task_id=task_id,
        status=ProcessingStatus.pending,
    )
    return task_id


def update_task(task_id: str, status: ProcessingStatus = None, progress: float = None,
                result: Dict[str, Any] = None, error: str = None):
    if task_id not in _tasks:
        return
    t = _tasks[task_id]
    if status:
        t.status = status
    if progress is not None:
        t.progress = progress
    if result is not None:
        t.result = result
    if error is not None:
        t.error = error
    t.updated_at = datetime.utcnow()


def get_task(task_id: str) -> TaskStatus | None:
    return _tasks.get(task_id)


async def run_background_task(
    task_id: str,
    coro: Coroutine,
):
    """Wrap a coroutine as a background task with status tracking."""
    update_task(task_id, status=ProcessingStatus.processing, progress=0.1)
    try:
        result = await coro
        update_task(task_id, status=ProcessingStatus.completed, progress=1.0, result=result)
        logger.info(f"Task {task_id} completed")
    except Exception as e:
        logger.exception(f"Task {task_id} failed")
        update_task(task_id, status=ProcessingStatus.failed, error=str(e))
