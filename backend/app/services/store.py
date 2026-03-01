"""
In-memory document registry.
In production, replace with PostgreSQL or MongoDB.
"""
import uuid
from typing import Dict, Optional
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class DocRecord:
    doc_id: str
    filename: str
    filepath: str
    task_id: str = ""
    created_at: datetime = field(default_factory=datetime.utcnow)
    parsed: bool = False
    indexed: bool = False
    structure: Optional[dict] = None


_store: Dict[str, DocRecord] = {}


def register_doc(filename: str, filepath: str, task_id: str = "") -> str:
    doc_id = str(uuid.uuid4())
    _store[doc_id] = DocRecord(
        doc_id=doc_id,
        filename=filename,
        filepath=filepath,
        task_id=task_id,
    )
    return doc_id


def get_doc(doc_id: str) -> Optional[DocRecord]:
    return _store.get(doc_id)


def list_docs() -> list:
    return list(_store.values())


def update_doc(doc_id: str, **kwargs):
    if doc_id in _store:
        for k, v in kwargs.items():
            setattr(_store[doc_id], k, v)


def delete_doc(doc_id: str):
    _store.pop(doc_id, None)
