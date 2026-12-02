"""Temporary in-memory metadata registry for uploaded resumes.

IMPORTANT:
This registry is a temporary Phase 3 mechanism to associate server-generated
``resume_id`` UUIDs with stored files in ``UPLOAD_DIR``. It will be replaced
with PostgreSQL / Supabase database persistence in a later phase.
"""

from dataclasses import dataclass
from threading import Lock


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
    """Thread-safe temporary registry for uploaded resume metadata."""

    def __init__(self) -> None:
        self._records: dict[str, ResumeMetadataRecord] = {}
        self._lock = Lock()

    def register(self, record: ResumeMetadataRecord) -> None:
        """Store metadata for a newly uploaded resume."""
        with self._lock:
            self._records[record.resume_id] = record

    def get(self, resume_id: str) -> ResumeMetadataRecord | None:
        """Retrieve metadata for a resume by its UUID, or None if absent."""
        with self._lock:
            return self._records.get(resume_id)

    def clear(self) -> None:
        """Clear all registered resume entries (primarily for test isolation)."""
        with self._lock:
            self._records.clear()


resume_registry = InMemoryResumeRegistry()
