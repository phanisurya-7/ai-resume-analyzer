"""Transactional persistence services for uploaded resumes and saved versions."""

from datetime import datetime, timezone
import logging
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.resume import ResumeDocument, ResumeVersion
from app.pdf_generation.schemas import TailoredResumePdfExportRequest
from app.resume.schemas import UploadedResumeData
from app.versions.schemas import (
    ResumeVersionCreateRequest,
    ResumeVersionDeleteData,
    ResumeVersionDetailData,
    ResumeVersionListData,
    ResumeVersionSummaryItem,
    ResumeVersionUpdateRequest,
)

logger = logging.getLogger(__name__)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _to_summary_item(version: ResumeVersion) -> ResumeVersionSummaryItem:
    return ResumeVersionSummaryItem(
        id=str(version.id),
        resume_document_id=str(version.resume_document_id),
        version_number=version.version_number,
        job_title=version.job_title,
        company_name=version.company_name,
        ats_score=version.ats_score,
        review_status=version.review_status,  # type: ignore[arg-type]
        created_at=version.created_at,
        updated_at=version.updated_at,
    )


def _to_detail_data(version: ResumeVersion) -> ResumeVersionDetailData:
    validated_draft = TailoredResumePdfExportRequest.model_validate(
        version.tailored_content
    )
    return ResumeVersionDetailData(
        id=str(version.id),
        resume_document_id=str(version.resume_document_id),
        version_number=version.version_number,
        job_title=version.job_title,
        company_name=version.company_name,
        job_description_snapshot=version.job_description_snapshot,
        ats_score=version.ats_score,
        review_status=version.review_status,  # type: ignore[arg-type]
        draft=validated_draft,
        created_at=version.created_at,
        updated_at=version.updated_at,
    )


def persist_uploaded_resume_document(
    db: Session,
    stored_resume: UploadedResumeData,
) -> ResumeDocument:
    """Persist metadata for a newly uploaded PDF inside a database transaction."""
    try:
        now = _utc_now()
        doc = ResumeDocument(
            id=UUID(stored_resume.resume_id),
            original_filename=stored_resume.filename,
            stored_filename=f"{stored_resume.resume_id}.pdf",
            file_size=stored_resume.file_size,
            content_type=stored_resume.content_type,
            status=stored_resume.status,
            next_version_number=1,
            created_at=now,
            updated_at=now,
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)
        return doc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed to persist uploaded resume document metadata.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to persist resume metadata in the database.",
        ) from exc


def get_persisted_resume_document(
    db: Session,
    resume_id: UUID,
) -> ResumeDocument | None:
    """Fetch a persisted ResumeDocument row by UUID, or None if absent."""
    try:
        return db.get(ResumeDocument, resume_id)
    except SQLAlchemyError as exc:
        logger.exception("Failed to query resume document metadata.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while retrieving resume metadata.",
        ) from exc


def _get_document_or_404(
    db: Session,
    resume_id: UUID,
    *,
    for_update: bool = False,
) -> ResumeDocument:
    stmt = select(ResumeDocument).where(ResumeDocument.id == resume_id)
    if for_update and db.bind is not None and db.bind.dialect.name != "sqlite":
        stmt = stmt.with_for_update()
    doc = db.scalar(stmt)
    if doc is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Resume not found.",
        )
    return doc


def _get_owned_version_or_404(
    db: Session,
    resume_id: UUID,
    version_id: UUID,
) -> ResumeVersion:
    _get_document_or_404(db, resume_id)
    stmt = select(ResumeVersion).where(
        ResumeVersion.id == version_id,
        ResumeVersion.resume_document_id == resume_id,
    )
    version = db.scalar(stmt)
    if version is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Resume version not found for this resume.",
        )
    return version


def create_resume_version(
    db: Session,
    resume_id: UUID,
    payload: ResumeVersionCreateRequest,
) -> ResumeVersionDetailData:
    """Create a sequential immutable snapshot version inside a transaction."""
    try:
        doc = _get_document_or_404(db, resume_id, for_update=True)
        assigned_version = doc.next_version_number
        now = _utc_now()
        doc.next_version_number = assigned_version + 1
        doc.updated_at = now

        version = ResumeVersion(
            resume_document_id=doc.id,
            version_number=assigned_version,
            job_title=payload.job_title,
            company_name=payload.company_name,
            job_description_snapshot=payload.job_description_snapshot,
            ats_score=payload.ats_score,
            tailored_content=payload.draft.model_dump(mode="json"),
            review_status=payload.review_status,
            created_at=now,
            updated_at=now,
        )
        db.add(version)
        db.commit()
        db.refresh(version)
        return _to_detail_data(version)
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        logger.warning("Version integrity conflict while creating resume version.")
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Version conflict detected while assigning sequential version number.",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error while saving resume version.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while saving resume version.",
        ) from exc


def list_resume_versions(
    db: Session,
    resume_id: UUID,
    upload_dir: Path,
) -> ResumeVersionListData:
    """List version metadata summaries for a persisted resume document."""
    try:
        doc = _get_document_or_404(db, resume_id)
        stmt = (
            select(ResumeVersion)
            .where(ResumeVersion.resume_document_id == doc.id)
            .order_by(ResumeVersion.version_number.desc())
        )
        versions = list(db.scalars(stmt))
        resolved_dir = upload_dir.resolve()
        source_path = (resolved_dir / doc.stored_filename).resolve()
        source_file_available = (
            source_path.parent == resolved_dir and source_path.is_file()
        )
        return ResumeVersionListData(
            resume_id=str(doc.id),
            original_filename=doc.original_filename,
            source_file_available=source_file_available,
            total_versions=len(versions),
            versions=[_to_summary_item(v) for v in versions],
        )
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        logger.exception("Database error while listing resume versions.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while listing resume versions.",
        ) from exc


def get_resume_version(
    db: Session,
    resume_id: UUID,
    version_id: UUID,
) -> ResumeVersionDetailData:
    """Retrieve full details for a single saved version owned by the resume."""
    try:
        version = _get_owned_version_or_404(db, resume_id, version_id)
        return _to_detail_data(version)
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        logger.exception("Database error while retrieving resume version.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while retrieving resume version.",
        ) from exc


def update_resume_version(
    db: Session,
    resume_id: UUID,
    version_id: UUID,
    payload: ResumeVersionUpdateRequest,
) -> ResumeVersionDetailData:
    """Update a saved version's draft/metadata while preserving identity and timestamps."""
    try:
        version = _get_owned_version_or_404(db, resume_id, version_id)
        version.tailored_content = payload.draft.model_dump(mode="json")
        version.job_title = payload.job_title
        version.company_name = payload.company_name
        version.job_description_snapshot = payload.job_description_snapshot
        version.ats_score = payload.ats_score
        version.review_status = payload.review_status
        version.updated_at = _utc_now()

        db.commit()
        db.refresh(version)
        return _to_detail_data(version)
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error while updating resume version.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while updating resume version.",
        ) from exc


def delete_resume_version(
    db: Session,
    resume_id: UUID,
    version_id: UUID,
) -> ResumeVersionDeleteData:
    """Delete a saved version inside a transaction without renumbering others."""
    try:
        version = _get_owned_version_or_404(db, resume_id, version_id)
        deleted_id = str(version.id)
        deleted_number = version.version_number
        db.delete(version)
        db.commit()
        return ResumeVersionDeleteData(
            resume_id=str(resume_id),
            deleted_version_id=deleted_id,
            deleted_version_number=deleted_number,
        )
    except HTTPException:
        db.rollback()
        raise
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Database error while deleting resume version.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error occurred while deleting resume version.",
        ) from exc
