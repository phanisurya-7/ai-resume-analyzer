"""SQLAlchemy ORM models for persistent resume documents and tailored versions."""

from datetime import datetime, timezone
import uuid

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


def _utc_now() -> datetime:
    """Return timezone-aware current UTC timestamp."""
    return datetime.now(timezone.utc)


class ResumeDocument(Base):
    """Persistent uploaded resume document metadata (PDF binaries remain on disk)."""

    __tablename__ = "resume_documents"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False)
    content_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        default="application/pdf",
    )
    status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="uploaded",
    )
    next_version_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
    )

    versions: Mapped[list["ResumeVersion"]] = relationship(
        "ResumeVersion",
        back_populates="resume_document",
        cascade="all, delete-orphan",
        order_by="ResumeVersion.version_number.desc()",
    )

    __table_args__ = (
        CheckConstraint("file_size >= 0", name="ck_resume_documents_file_size_nonneg"),
        CheckConstraint("next_version_number >= 1", name="ck_resume_documents_next_ver_pos"),
        Index("ix_resume_documents_created_at", "created_at"),
    )


class ResumeVersion(Base):
    """Persistent snapshot of a user-edited tailored resume version."""

    __tablename__ = "resume_versions"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    resume_document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("resume_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    job_title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    company_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    job_description_snapshot: Mapped[str | None] = mapped_column(Text, nullable=True)
    ats_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    tailored_content: Mapped[dict] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=False,
    )
    review_status: Mapped[str] = mapped_column(
        String(40),
        nullable=False,
        default="pending_user_review",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        onupdate=_utc_now,
    )

    resume_document: Mapped[ResumeDocument] = relationship(
        "ResumeDocument",
        back_populates="versions",
    )

    __table_args__ = (
        UniqueConstraint(
            "resume_document_id",
            "version_number",
            name="uq_resume_version_number",
        ),
        CheckConstraint("version_number >= 1", name="ck_resume_version_positive"),
        CheckConstraint(
            "ats_score IS NULL OR (ats_score >= 0.0 AND ats_score <= 100.0)",
            name="ck_resume_version_ats_score_range",
        ),
        CheckConstraint(
            "review_status IN ('pending_user_review', 'approved_by_user')",
            name="ck_resume_version_review_status",
        ),
        Index("ix_resume_versions_doc_created", "resume_document_id", "created_at"),
    )
