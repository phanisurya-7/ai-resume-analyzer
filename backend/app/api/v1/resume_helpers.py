"""Shared FastAPI dependencies and orchestration helpers for resume endpoints."""

import logging
from pathlib import Path
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.job_description.parser import (
    JobDescriptionValidationError,
    analyze_job_description,
)
from app.job_description.schemas import JobDescriptionAnalysisData
from app.matching.matcher import match_resume_to_job
from app.matching.schemas import ResumeMatchData
from app.resume.analyzer import analyze_resume
from app.resume.pdf_extractor import PDFExtractionError, extract_text_from_pdf
from app.resume.registry import ResumeMetadataRecord, resume_registry
from app.resume.schemas import ResumeAnalysisData, ResumeExtractionResult
from app.resume.section_detector import detect_resume_sections
from app.versions.service import get_persisted_resume_document

logger = logging.getLogger(__name__)


def get_upload_dir() -> Path:
    """Provide the configured private upload directory (overridable in tests)."""
    return settings.upload_path


def _resolve_and_extract_resume(
    resume_id: UUID,
    upload_dir: Path,
    db: Session | None = None,
) -> tuple[str, ResumeMetadataRecord, ResumeExtractionResult]:
    """Resolve stored PDF via memory registry or DB and extract its text cleanly."""
    resume_id_str = str(resume_id)
    persisted_doc = None
    record = resume_registry.get(resume_id_str)
    if record is None and db is not None:
        persisted_doc = get_persisted_resume_document(db, resume_id)
        if persisted_doc is not None:
            record = ResumeMetadataRecord(
                resume_id=str(persisted_doc.id),
                filename=persisted_doc.original_filename,
                stored_filename=persisted_doc.stored_filename,
                file_size=persisted_doc.file_size,
                content_type=persisted_doc.content_type,
                status=persisted_doc.status,
            )
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Resume not found.",
        )

    resolved_dir = upload_dir.resolve()
    target_path = (resolved_dir / record.stored_filename).resolve()
    if target_path.parent != resolved_dir or not target_path.is_file():
        if persisted_doc is not None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=(
                    "Source PDF file for this saved resume record is unavailable on disk; "
                    "previously saved versions remain accessible."
                ),
            )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Stored resume file could not be found.",
        )

    try:
        extraction = extract_text_from_pdf(
            file_path=target_path,
            filename=record.filename,
        )
    except PDFExtractionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    except Exception as exc:
        logger.exception("Unexpected error during resume text extraction.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred while processing the resume.",
        ) from exc

    return resume_id_str, record, extraction


def _run_resume_jd_matching_pipeline(
    resume_id: UUID,
    upload_dir: Path,
    job_description_text: str,
    db: Session | None = None,
) -> tuple[
    ResumeExtractionResult,
    ResumeAnalysisData,
    JobDescriptionAnalysisData,
    ResumeMatchData,
]:
    """Run extraction, resume analysis, JD parsing, and matching cleanly."""
    resume_id_str, record, extraction = _resolve_and_extract_resume(
        resume_id=resume_id,
        upload_dir=upload_dir,
        db=db,
    )

    resume_analysis = analyze_resume(
        resume_id=resume_id_str,
        extracted_text=extraction.raw_text,
        filename=record.filename,
        page_count=extraction.metadata.page_count,
    )

    try:
        jd_analysis = analyze_job_description(job_description_text)
    except JobDescriptionValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    match_result = match_resume_to_job(
        resume_analysis=resume_analysis,
        job_description_analysis=jd_analysis,
    )
    return extraction, resume_analysis, jd_analysis, match_result


def _extract_optional_header_contact(raw_text: str) -> tuple[str | None, list[str] | None]:
    """Extract candidate name/contact lines only if personal_information was detected."""
    sections = detect_resume_sections(raw_text)
    personal_sec = next(
        (sec for sec in sections.detected_sections if sec.section_name == "personal_information"),
        None,
    )
    if personal_sec is None or not personal_sec.content.strip():
        return None, None

    lines = [line.strip() for line in personal_sec.content.splitlines() if line.strip()]
    if not lines:
        return None, None

    first = lines[0]
    first_lower = first.lower()
    looks_like_contact_only = (
        "@" in first
        or "http://" in first_lower
        or "https://" in first_lower
        or "linkedin.com" in first_lower
        or "github.com" in first_lower
        or sum(ch.isdigit() for ch in first) >= 7
    )
    if looks_like_contact_only:
        return None, lines[:10]

    candidate_name = first[:150]
    contact_lines = [line[:200] for line in lines[1:11]] if len(lines) > 1 else None
    return candidate_name, contact_lines
