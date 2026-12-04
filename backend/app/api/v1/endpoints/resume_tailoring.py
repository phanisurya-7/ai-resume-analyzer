"""Resume content tailoring and PDF export endpoints."""

import hashlib
import logging
from pathlib import Path
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Path as ApiPath,
    Response,
    status,
)
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.ai import GeminiProvider, get_ai_provider
from app.api.v1.resume_helpers import (
    _extract_optional_header_contact,
    _resolve_and_extract_resume,
    _run_resume_jd_matching_pipeline,
    get_upload_dir,
)
from app.api.v1.schemas import ErrorDetailResponse
from app.core.config import settings
from app.db.session import get_optional_db
from app.pdf_generation.generator import PDFGenerationError, generate_tailored_resume_pdf
from app.pdf_generation.schemas import TailoredResumePdfExportRequest
from app.tailoring.engine import tailor_resume
from app.tailoring.schemas import TailoredResumeResponse, TailorResumeRequest
from app.usage import (
    TAILOR_CACHE_SCHEMA_VERSION,
    TailoringExecutionState,
    UsagePersistenceError,
    build_tailor_cache_key,
    enforce_ai_rate_limit,
    get_cached_tailoring,
    set_cached_tailoring,
)
from app.versions.service import get_persisted_resume_document

logger = logging.getLogger(__name__)

router = APIRouter()


def _build_tailor_request_cache_key(
    *,
    resume_id: str,
    filename: str,
    extracted_text: str,
    normalized_jd_text: str,
) -> str:
    """Build SHA-256 tailoring cache key incorporating content, JD, provider, model, and version."""
    content_fingerprint = hashlib.sha256(
        f"{filename}|{extracted_text}".encode("utf-8")
    ).hexdigest()
    provider = get_ai_provider()
    model_name = provider.model if isinstance(provider, GeminiProvider) else "deterministic"
    return build_tailor_cache_key(
        resume_id=resume_id,
        job_description_text=normalized_jd_text,
        ai_provider=provider.provider_name,
        model=model_name,
        resume_content_fingerprint=content_fingerprint,
        prompt_version=TAILOR_CACHE_SCHEMA_VERSION,
    )


def _end_clean_read_transaction(db: Session) -> None:
    """Close idle read-only transactions promptly before external work."""
    try:
        if db.in_transaction() and not (db.new or db.dirty or db.deleted):
            db.commit()
    except SQLAlchemyError:
        db.rollback()


def _rollback_quietly(db: Session) -> None:
    try:
        db.rollback()
    except SQLAlchemyError:
        pass


@router.post(
    "/{resume_id}/tailor",
    response_model=TailoredResumeResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(enforce_ai_rate_limit)],
    summary="Generate tailored resume content for a target job description",
    description=(
        "Reuses PDF extraction, resume analysis, JD parsing, and matching to create "
        "a fact-preserving tailored resume draft without overwriting the original PDF, "
        "fabricating missing skills, or persisting tailored content."
    ),
    responses={
        400: {"model": ErrorDetailResponse, "description": "Invalid, encrypted, or corrupted PDF document."},
        404: {"model": ErrorDetailResponse, "description": "Resume ID or stored PDF file not found."},
        422: {"model": ErrorDetailResponse, "description": "Invalid resume ID format, invalid JD input, or unextractable PDF."},
        500: {"model": ErrorDetailResponse, "description": "Unexpected server error during resume tailoring."},
    },
)
def tailor_uploaded_resume(
    payload: TailorResumeRequest,
    resume_id: UUID = ApiPath(..., description="UUID of the previously uploaded resume."),
    upload_dir: Path = Depends(get_upload_dir),
    db: Session | None = Depends(get_optional_db),
) -> TailoredResumeResponse:
    """Create deterministic, fact-preserving tailored resume content for a target JD."""
    extraction, resume_analysis, jd_analysis, match_result = _run_resume_jd_matching_pipeline(
        resume_id=resume_id,
        upload_dir=upload_dir,
        job_description_text=payload.job_description_text,
        db=db,
    )

    cache_key = _build_tailor_request_cache_key(
        resume_id=str(resume_id),
        filename=resume_analysis.filename,
        extracted_text=extraction.raw_text,
        normalized_jd_text=jd_analysis.normalized_text,
    )

    if db is not None:
        _end_clean_read_transaction(db)
        try:
            cached = get_cached_tailoring(db, cache_key=cache_key)
        except UsagePersistenceError:
            logger.warning("Tailoring cache lookup failed; continuing without cache.")
            _rollback_quietly(db)
            cached = None
        else:
            _end_clean_read_transaction(db)
            if cached is not None:
                return TailoredResumeResponse(
                    success=True,
                    message="Resume tailored successfully for target job description",
                    data=cached,
                )

    execution_state = TailoringExecutionState()
    tailored = tailor_resume(
        resume_analysis=resume_analysis,
        job_description_analysis=jd_analysis,
        matching_result=match_result,
        extracted_text=extraction.raw_text,
        db=db,
        execution_state=execution_state,
    )

    if db is not None and execution_state.is_cacheable:
        try:
            set_cached_tailoring(
                db,
                cache_key=cache_key,
                payload=tailored,
                ttl_seconds=settings.AI_TAILOR_CACHE_TTL_SECONDS,
            )
        except UsagePersistenceError:
            logger.warning("Tailoring cache write failed; returning generated output.")
            _rollback_quietly(db)

    return TailoredResumeResponse(
        success=True,
        message="Resume tailored successfully for target job description",
        data=tailored,
    )


@router.post(
    "/{resume_id}/export-pdf",
    status_code=status.HTTP_200_OK,
    summary="Export the user-edited tailored resume preview as an ATS-friendly PDF",
    description=(
        "Generates an in-memory ATS-friendly A4 PDF document from the user's current "
        "edited tailored resume draft without overwriting the original uploaded PDF or "
        "persisting exported files."
    ),
    responses={
        200: {
            "content": {"application/pdf": {}},
            "description": "Downloadable tailored resume PDF.",
        },
        400: {"model": ErrorDetailResponse, "description": "Invalid, encrypted, or corrupted stored PDF document."},
        404: {"model": ErrorDetailResponse, "description": "Resume ID or stored PDF file not found."},
        422: {"model": ErrorDetailResponse, "description": "Invalid resume ID format or invalid export payload."},
        500: {"model": ErrorDetailResponse, "description": "Unexpected server error during PDF generation."},
    },
)
def export_tailored_resume_pdf(
    payload: TailoredResumePdfExportRequest,
    resume_id: UUID = ApiPath(..., description="UUID of the previously uploaded resume."),
    upload_dir: Path = Depends(get_upload_dir),
    db: Session | None = Depends(get_optional_db),
) -> Response:
    """Validate draft payload and generate an in-memory PDF for download."""
    effective_payload = payload
    try:
        _resume_id_str, _record, extraction = _resolve_and_extract_resume(
            resume_id=resume_id,
            upload_dir=upload_dir,
            db=db,
        )
        if payload.candidate_name is None and payload.contact_info is None:
            detected_name, detected_contact = _extract_optional_header_contact(extraction.raw_text)
            if detected_name or detected_contact:
                effective_payload = payload.model_copy(
                    update={
                        "candidate_name": detected_name,
                        "contact_info": detected_contact,
                    }
                )
    except HTTPException:
        # Allow exporting an edited draft if the ResumeDocument persists in DB
        # even when the temporary uploaded PDF file is no longer on disk.
        if db is None or get_persisted_resume_document(db, resume_id) is None:
            raise

    try:
        pdf_bytes = generate_tailored_resume_pdf(effective_payload)
    except PDFGenerationError as exc:
        logger.exception("Failed to generate tailored resume PDF.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate tailored resume PDF.",
        ) from exc

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'attachment; filename="tailored_resume.pdf"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
