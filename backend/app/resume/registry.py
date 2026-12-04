"""Bounded in-memory metadata lookup cache for uploaded resumes.

This registry provides fast process-local lookups associating ``resume_id`` UUIDs
with stored PDF filenames in ``UPLOAD_DIR``. Persistent storage is backed by
``ResumeDocument`` rows in the configured SQLite or PostgreSQL database.
"""

from collections import OrderedDict
from dataclasses import dataclass
from threading import Lock

from app.core.config import settings


@dataclass(frozen=True)
class ResumeMetadataRecord:
    """In-memory metadata describing a stored PDF resume."""

    resume_id: str
    filename: str
    stored_filename: str
    file_size: int
    content_type: str = "application/pdf"
    status: str = "uploaded"


class InMemoryResumeRegistry:
    """Thread-safe, capacity-bounded registry for uploaded resume metadata."""

    def __init__(self, max_entries: int = 500) -> None:
        if max_entries <= 0:
            raise ValueError("max_entries must be a positive integer.")
        self._max_entries = max_entries
        self._records: OrderedDict[str, ResumeMetadataRecord] = OrderedDict()
        self._lock = Lock()

    @property
    def max_entries(self) -> int:
        """Maximum number of metadata entries held in memory before FIFO eviction."""
        return self._max_entries

    def __len__(self) -> int:
        with self._lock:
            return len(self._records)

    def register(self, record: ResumeMetadataRecord) -> None:
        """Store metadata for an uploaded resume, evicting oldest entries if full."""
        with self._lock:
            if record.resume_id in self._records:
                self._records.move_to_end(record.resume_id)
                self._records[record.resume_id] = record
                return

            self._records[record.resume_id] = record
            while len(self._records) > self._max_entries:
                self._records.popitem(last=False)

    def get(self, resume_id: str) -> ResumeMetadataRecord | None:
        """Retrieve metadata for a resume by its UUID, or None if absent."""
        with self._lock:
            return self._records.get(resume_id)

    def clear(self) -> None:
        """Clear all registered resume entries (primarily for test isolation)."""
        with self._lock:
            self._records.clear()


resume_registry = InMemoryResumeRegistry(max_entries=settings.MAX_REGISTRY_ENTRIES)
