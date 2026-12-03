"""Resume upload, analysis, tailoring, PDF export, and version management endpoints.

NOTE: Single-user / local-use application without built-in authentication.
Publicly hosted instances must be placed behind external access controls
(e.g., reverse-proxy authentication, network isolation, and rate limiting).
"""

import logging
from pathlib import Path
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Path as ApiPath,
    Response,
    UploadFile,
    status,
)
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.ats.schemas import ATSScoreRequest, ATSScoreResponse
from app.ats.scorer import calculate_ats_score
from app.core.config import settings
from app.db.session import get_db, get_optional_db
from app.job_description.parser import (
    JobDescriptionValidationError,
    analyze_job_description,
)
from app.job_description.schemas import JobDescriptionAnalysisData
from app.matching.matcher import match_resume_to_job
from app.matching.schemas import ResumeMatchData, ResumeMatchRequest, ResumeMatchResponse
from app.pdf_generation.generator import PDFGenerationError, generate_tailored_resume_pdf
from app.pdf_generation.schemas import TailoredResumePdfExportRequest
from app.recommendations.engine import generate_recommendations
from app.recommendations.schemas import RecommendationsRequest, RecommendationsResponse
from app.resume.analyzer import analyze_resume
from app.tailoring.engine import tailor_resume
from app.tailoring.schemas import TailoredResumeResponse, TailorResumeRequest
from app.resume.pdf_extractor import PDFExtractionError, extract_text_from_pdf
from app.resume.registry import ResumeMetadataRecord, resume_registry
from app.resume.schemas import (
    ExtractedResumeData,
    ResumeAnalysisData,
    ResumeAnalysisResponse,
    ResumeExtractionResponse,
    ResumeExtractionResult,
    ResumeSectionsData,
    ResumeSectionsResponse,
    ResumeSkillsData,
    ResumeSkillsResponse,
    ResumeUploadResponse,
)
from app.resume.section_detector import detect_resume_sections
from app.resume.skill_extractor import extract_skills_from_sections
from app.resume.validators import ResumeUploadError, validate_and_store_resume
from app.versions.schemas import (
    ResumeVersionCreateRequest,
    ResumeVersionDeleteResponse,
    ResumeVersionDetailResponse,
    ResumeVersionListResponse,
    ResumeVersionUpdateRequest,
)
from app.versions.service import (
    create_resume_version,
    delete_resume_version,
    get_persisted_resume_document,
    get_resume_version,
    list_resume_versions,
    persist_uploaded_resume_document,
    update_resume_version,
)

logger = logging.getLogger(__name__)

router = APIRouter()


class ErrorDetailResponse(BaseModel):
    """Standard FastAPI error payload."""

    detail: str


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


@router.post(
    "/upload",
    response_model=ResumeUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a PDF resume",
    description=(
        "Securely validates and stores a PDF resume using a server-generated UUID "
        "filename outside publicly served frontend assets. "
        "Designed for single-user/local use without built-in authentication; "
        "publicly hosted instances require external access controls."
    ),
    responses={
        400: {"model": ErrorDetailResponse, "description": "Invalid, empty, encrypted, or corrupted PDF content."},
        413: {"model": ErrorDetailResponse, "description": "Uploaded file exceeds MAX_UPLOAD_SIZE."},
        415: {"model": ErrorDetailResponse, "description": "Unsupported file type (only .pdf is allowed)."},
        422: {"model": ErrorDetailResponse, "description": "Invalid request payload or filename."},
        500: {"model": ErrorDetailResponse, "description": "Unexpected server error during upload processing."},
    },
)
async def upload_resume(
    file: UploadFile = File(..., description="PDF resume file to upload."),
    upload_dir: Path = Depends(get_upload_dir),
    db: Session | None = Depends(get_optional_db),
) -> ResumeUploadResponse:
    """Validate and store a PDF resume upload, persisting metadata when DB is configured."""
    stored_resume = None
    try:
        stored_resume = await validate_and_store_resume(
            file=file,
            upload_dir=upload_dir,
        )
        if db is not None:
            try:
                persist_uploaded_resume_document(db, stored_resume)
            except Exception:
                # Avoid leaving orphaned PDFs on disk if DB persistence fails.
                target_path = (upload_dir.resolve() / f"{stored_resume.resume_id}.pdf").resolve()
                if target_path.parent == upload_dir.resolve() and target_path.is_file():
                    target_path.unlink(missing_ok=True)
                raise

        resume_registry.register(
            ResumeMetadataRecord(
                resume_id=stored_resume.resume_id,
                filename=stored_resume.filename,
                stored_filename=f"{stored_resume.resume_id}.pdf",
                file_size=stored_resume.file_size,
                content_type=stored_resume.content_type,
                status=stored_resume.status,
            )
        )
        return ResumeUploadResponse(
            success=True,
            message="Resume uploaded successfully",
            data=stored_resume,
        )
    except ResumeUploadError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    finally:
        await file.close()


@router.post(
    "/{resume_id}/extract",
    response_model=ResumeExtractionResponse,
    status_code=status.HTTP_200_OK,
    summary="Extract text from an uploaded PDF resume",
    description=(
        "Retrieves a previously uploaded PDF resume by its UUID and extracts "
        "normalized plain text page by page using PyMuPDF. "
        "Uses a temporary in-memory metadata registry until database persistence is added."
    ),
    responses={
        400: {"model": ErrorDetailResponse, "description": "Invalid, encrypted, or corrupted PDF document."},
        404: {"model": ErrorDetailResponse, "description": "Resume ID or stored PDF file not found."},
        422: {"model": ErrorDetailResponse, "description": "Invalid resume ID format or image-only/empty PDF with no extractable text."},
        500: {"model": ErrorDetailResponse, "description": "Unexpected server error during text extraction."},
    },
)
def extract_resume_text(
    resume_id: UUID = ApiPath(..., description="UUID of the previously uploaded resume."),
    upload_dir: Path = Depends(get_upload_dir),
    db: Session | None = Depends(get_optional_db),
) -> ResumeExtractionResponse:
    """Extract readable text and metadata from a previously uploaded PDF resume."""
    resume_id_str, record, extraction = _resolve_and_extract_resume(
        resume_id=resume_id,
        upload_dir=upload_dir,
        db=db,
    )

    return ResumeExtractionResponse(
        success=True,
        message="Resume text extracted successfully",
        data=ExtractedResumeData(
            resume_id=resume_id_str,
            filename=record.filename,
            page_count=extraction.metadata.page_count,
            character_count=extraction.metadata.character_count,
            extracted_text=extraction.raw_text,
        ),
    )


@router.post(
    "/{resume_id}/sections",
    response_model=ResumeSectionsResponse,
    status_code=status.HTTP_200_OK,
    summary="Detect structured sections from an uploaded PDF resume",
    description=(
        "Extracts text from a previously uploaded PDF resume and detects standard "
        "resume sections deterministically using rule-based heading analysis."
    ),
    responses={
        400: {"model": ErrorDetailResponse, "description": "Invalid, encrypted, or corrupted PDF document."},
        404: {"model": ErrorDetailResponse, "description": "Resume ID or stored PDF file not found."},
        422: {"model": ErrorDetailResponse, "description": "Invalid resume ID format or image-only/empty PDF with no extractable text."},
        500: {"model": ErrorDetailResponse, "description": "Unexpected server error during section detection."},
    },
)
def detect_sections_for_resume(
    resume_id: UUID = ApiPath(..., description="UUID of the previously uploaded resume."),
    upload_dir: Path = Depends(get_upload_dir),
    db: Session | None = Depends(get_optional_db),
) -> ResumeSectionsResponse:
    """Extract text from a stored resume PDF and detect its structured sections."""
    resume_id_str, _record, extraction = _resolve_and_extract_resume(
        resume_id=resume_id,
        upload_dir=upload_dir,
        db=db,
    )

    detection = detect_resume_sections(extraction.raw_text)

    return ResumeSectionsResponse(
        success=True,
        message="Resume sections detected successfully",
        data=ResumeSectionsData(
            resume_id=resume_id_str,
            detected_sections=detection.detected_sections,
            missing_sections=detection.missing_sections,
        ),
    )


@router.post(
    "/{resume_id}/skills",
    response_model=ResumeSkillsResponse,
    status_code=status.HTTP_200_OK,
    summary="Extract technical and soft skills from an uploaded PDF resume",
    description=(
        "Reuses PDF text extraction and section detection to deterministically "
        "extract deduplicated technical and soft skills from relevant resume sections."
    ),
    responses={
        400: {"model": ErrorDetailResponse, "description": "Invalid, encrypted, or corrupted PDF document."},
        404: {"model": ErrorDetailResponse, "description": "Resume ID or stored PDF file not found."},
        422: {"model": ErrorDetailResponse, "description": "Invalid resume ID format or image-only/empty PDF with no extractable text."},
        500: {"model": ErrorDetailResponse, "description": "Unexpected server error during skill extraction."},
    },
)
def extract_skills_for_resume(
    resume_id: UUID = ApiPath(..., description="UUID of the previously uploaded resume."),
    upload_dir: Path = Depends(get_upload_dir),
    db: Session | None = Depends(get_optional_db),
) -> ResumeSkillsResponse:
    """Extract technical and soft skills from a stored PDF resume."""
    resume_id_str, _record, extraction = _resolve_and_extract_resume(
        resume_id=resume_id,
        upload_dir=upload_dir,
        db=db,
    )

    sections = detect_resume_sections(extraction.raw_text)
    skills = extract_skills_from_sections(sections)

    return ResumeSkillsResponse(
        success=True,
        message="Resume skills extracted successfully",
        data=ResumeSkillsData(
            resume_id=resume_id_str,
            technical_skills=skills.technical_skills,
            soft_skills=skills.soft_skills,
            total_skills=len(skills.technical_skills) + len(skills.soft_skills),
        ),
    )


@router.post(
    "/{resume_id}/analyze",
    response_model=ResumeAnalysisResponse,
    status_code=status.HTTP_200_OK,
    summary="Run unified deterministic resume analysis",
    description=(
        "Retrieves a previously uploaded PDF resume by UUID, extracts its text, "
        "detects structured sections, extracts technical and soft skills, and "
        "computes document metrics deterministically without external AI APIs."
    ),
    responses={
        400: {"model": ErrorDetailResponse, "description": "Invalid, encrypted, or corrupted PDF document."},
        404: {"model": ErrorDetailResponse, "description": "Resume ID or stored PDF file not found."},
        422: {"model": ErrorDetailResponse, "description": "Invalid resume ID format or image-only/empty PDF with no extractable text."},
        500: {"model": ErrorDetailResponse, "description": "Unexpected server error during resume analysis."},
    },
)
def analyze_uploaded_resume(
    resume_id: UUID = ApiPath(..., description="UUID of the previously uploaded resume."),
    upload_dir: Path = Depends(get_upload_dir),
    db: Session | None = Depends(get_optional_db),
) -> ResumeAnalysisResponse:
    """Run unified deterministic analysis on a stored PDF resume."""
    resume_id_str, record, extraction = _resolve_and_extract_resume(
        resume_id=resume_id,
        upload_dir=upload_dir,
        db=db,
    )

    analysis = analyze_resume(
        resume_id=resume_id_str,
        extracted_text=extraction.raw_text,
        filename=record.filename,
        page_count=extraction.metadata.page_count,
    )

    return ResumeAnalysisResponse(
        success=True,
        message="Resume analyzed successfully",
        data=analysis,
    )


@router.post(
    "/{resume_id}/match",
    response_model=ResumeMatchResponse,
    status_code=status.HTTP_200_OK,
    summary="Match an uploaded PDF resume against a job description",
    description=(
        "Resolves and analyzes a stored PDF resume by UUID, parses the supplied "
        "job description text deterministically, and returns structured skill and "
        "qualification matching results without AI or database persistence."
    ),
    responses={
        400: {"model": ErrorDetailResponse, "description": "Invalid, encrypted, or corrupted PDF document."},
        404: {"model": ErrorDetailResponse, "description": "Resume ID or stored PDF file not found."},
        422: {"model": ErrorDetailResponse, "description": "Invalid resume ID format, invalid JD input, or unextractable PDF."},
        500: {"model": ErrorDetailResponse, "description": "Unexpected server error during matching."},
    },
)
def match_uploaded_resume_to_job(
    payload: ResumeMatchRequest,
    resume_id: UUID = ApiPath(..., description="UUID of the previously uploaded resume."),
    upload_dir: Path = Depends(get_upload_dir),
    db: Session | None = Depends(get_optional_db),
) -> ResumeMatchResponse:
    """Compare an analyzed stored resume against parsed job description requirements."""
    _, _, _, match_result = _run_resume_jd_matching_pipeline(
        resume_id=resume_id,
        upload_dir=upload_dir,
        job_description_text=payload.job_description_text,
        db=db,
    )

    return ResumeMatchResponse(
        success=True,
        message="Resume matched against job description successfully",
        data=match_result,
    )


@router.post(
    "/{resume_id}/ats-score",
    response_model=ATSScoreResponse,
    status_code=status.HTTP_200_OK,
    summary="Calculate explainable ATS-style score for an uploaded resume",
    description=(
        "Evaluates a stored PDF resume against a job description using deterministic "
        "weighted scoring across skill match, verified qualifications, resume structure, "
        "and contact/readability signals without external AI or persistence."
    ),
    responses={
        400: {"model": ErrorDetailResponse, "description": "Invalid, encrypted, or corrupted PDF document."},
        404: {"model": ErrorDetailResponse, "description": "Resume ID or stored PDF file not found."},
        422: {"model": ErrorDetailResponse, "description": "Invalid resume ID format, invalid JD input, or unextractable PDF."},
        500: {"model": ErrorDetailResponse, "description": "Unexpected server error during ATS-style scoring."},
    },
)
def score_uploaded_resume_ats(
    payload: ATSScoreRequest,
    resume_id: UUID = ApiPath(..., description="UUID of the previously uploaded resume."),
    upload_dir: Path = Depends(get_upload_dir),
    db: Session | None = Depends(get_optional_db),
) -> ATSScoreResponse:
    """Calculate a transparent ATS-style score for a stored PDF resume against a JD."""
    extraction, resume_analysis, jd_analysis, match_result = _run_resume_jd_matching_pipeline(
        resume_id=resume_id,
        upload_dir=upload_dir,
        job_description_text=payload.job_description_text,
        db=db,
    )

    ats_result = calculate_ats_score(
        resume_analysis=resume_analysis,
        job_description_analysis=jd_analysis,
        matching_result=match_result,
        extracted_text=extraction.raw_text,
    )

    return ATSScoreResponse(
        success=True,
        message="ATS-style score calculated successfully",
        data=ats_result,
    )


@router.post(
    "/{resume_id}/recommendations",
    response_model=RecommendationsResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate deterministic ATS recommendations for an uploaded resume",
    description=(
        "Runs PDF extraction, resume analysis, JD parsing, resume-JD matching, and "
        "ATS-style scoring, then generates actionable, non-fabricating recommendations "
        "with priority counts without external AI or persistence."
    ),
    responses={
        400: {"model": ErrorDetailResponse, "description": "Invalid, encrypted, or corrupted PDF document."},
        404: {"model": ErrorDetailResponse, "description": "Resume ID or stored PDF file not found."},
        422: {"model": ErrorDetailResponse, "description": "Invalid resume ID format, invalid JD input, or unextractable PDF."},
        500: {"model": ErrorDetailResponse, "description": "Unexpected server error during recommendation generation."},
    },
)
def generate_resume_recommendations(
    payload: RecommendationsRequest,
    resume_id: UUID = ApiPath(..., description="UUID of the previously uploaded resume."),
    upload_dir: Path = Depends(get_upload_dir),
    db: Session | None = Depends(get_optional_db),
) -> RecommendationsResponse:
    """Generate actionable, evidence-based recommendations for a stored PDF resume."""
    extraction, resume_analysis, jd_analysis, match_result = _run_resume_jd_matching_pipeline(
        resume_id=resume_id,
        upload_dir=upload_dir,
        job_description_text=payload.job_description_text,
        db=db,
    )

    ats_result = calculate_ats_score(
        resume_analysis=resume_analysis,
        job_description_analysis=jd_analysis,
        matching_result=match_result,
        extracted_text=extraction.raw_text,
    )

    recommendations_result = generate_recommendations(
        resume_analysis=resume_analysis,
        job_description_analysis=jd_analysis,
        matching_result=match_result,
        ats_score_result=ats_result,
        extracted_text=extraction.raw_text,
    )

    return RecommendationsResponse(
        success=True,
        message="Resume recommendations generated successfully",
        data=recommendations_result,
    )


@router.post(
    "/{resume_id}/tailor",
    response_model=TailoredResumeResponse,
    status_code=status.HTTP_200_OK,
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

    tailored = tailor_resume(
        resume_analysis=resume_analysis,
        job_description_analysis=jd_analysis,
        matching_result=match_result,
        extracted_text=extraction.raw_text,
    )

    return TailoredResumeResponse(
        success=True,
        message="Resume tailored successfully for target job description",
        data=tailored,
    )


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


def _try_enrich_header_from_source_pdf(
    draft: TailoredResumePdfExportRequest,
    resume_id: UUID,
    upload_dir: Path,
    db: Session,
) -> TailoredResumePdfExportRequest:
    """Optionally enrich candidate header from source PDF if present; never fail if absent."""
    if draft.candidate_name is not None or draft.contact_info is not None:
        return draft
    try:
        _, _, extraction = _resolve_and_extract_resume(
            resume_id=resume_id,
            upload_dir=upload_dir,
            db=db,
        )
    except HTTPException:
        return draft

    detected_name, detected_contact = _extract_optional_header_contact(extraction.raw_text)
    if not detected_name and not detected_contact:
        return draft
    return draft.model_copy(
        update={
            "candidate_name": detected_name,
            "contact_info": detected_contact,
        }
    )


@router.post(
    "/{resume_id}/versions",
    response_model=ResumeVersionDetailResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Save a new tailored resume version",
    description=(
        "Saves the user's current edited tailored resume draft as a sequential historical "
        "version linked to the uploaded resume document. Designed for single-user/local use "
        "without built-in authentication; publicly hosted instances require external access "
        "controls, as UUIDs alone do not provide multi-user authorization."
    ),
    responses={
        404: {"model": ErrorDetailResponse, "description": "Resume document not found."},
        409: {"model": ErrorDetailResponse, "description": "Concurrent version numbering conflict."},
        422: {"model": ErrorDetailResponse, "description": "Invalid resume ID or version payload."},
        503: {"model": ErrorDetailResponse, "description": "Database persistence is not configured."},
    },
)
def save_resume_version(
    payload: ResumeVersionCreateRequest,
    resume_id: UUID = ApiPath(..., description="UUID of the uploaded resume document."),
    db: Session = Depends(get_db),
) -> ResumeVersionDetailResponse:
    """Persist a new tailored resume version in the database."""
    created = create_resume_version(db, resume_id, payload)
    return ResumeVersionDetailResponse(
        success=True,
        message=f"Saved resume version v{created.version_number}",
        data=created,
    )


@router.get(
    "/{resume_id}/versions",
    response_model=ResumeVersionListResponse,
    status_code=status.HTTP_200_OK,
    summary="List saved tailored versions for a resume",
    description=(
        "Returns summary metadata for all saved versions belonging to a resume document, "
        "plus whether the original uploaded PDF file is still available on disk."
    ),
    responses={
        404: {"model": ErrorDetailResponse, "description": "Resume document not found."},
        422: {"model": ErrorDetailResponse, "description": "Invalid resume ID format."},
        503: {"model": ErrorDetailResponse, "description": "Database persistence is not configured."},
    },
)
def list_versions_for_resume(
    resume_id: UUID = ApiPath(..., description="UUID of the uploaded resume document."),
    upload_dir: Path = Depends(get_upload_dir),
    db: Session = Depends(get_db),
) -> ResumeVersionListResponse:
    """List saved versions for a persisted resume document."""
    listed = list_resume_versions(db, resume_id, upload_dir)
    return ResumeVersionListResponse(
        success=True,
        message="Resume versions retrieved successfully",
        data=listed,
    )


@router.get(
    "/{resume_id}/versions/{version_id}",
    response_model=ResumeVersionDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve a specific saved resume version",
    description="Retrieves full metadata and stored editable draft JSON for a saved version.",
    responses={
        404: {"model": ErrorDetailResponse, "description": "Resume or version not found."},
        422: {"model": ErrorDetailResponse, "description": "Invalid resume ID or version ID."},
        503: {"model": ErrorDetailResponse, "description": "Database persistence is not configured."},
    },
)
def retrieve_resume_version(
    resume_id: UUID = ApiPath(..., description="UUID of the resume document."),
    version_id: UUID = ApiPath(..., description="UUID of the saved resume version."),
    db: Session = Depends(get_db),
) -> ResumeVersionDetailResponse:
    """Fetch complete details for a saved resume version."""
    detail = get_resume_version(db, resume_id, version_id)
    return ResumeVersionDetailResponse(
        success=True,
        message="Resume version retrieved successfully",
        data=detail,
    )


@router.put(
    "/{resume_id}/versions/{version_id}",
    response_model=ResumeVersionDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Update an existing saved resume version",
    description=(
        "Updates the stored draft and metadata for an existing saved version while "
        "preserving its version ID, sequential version number, and creation timestamp."
    ),
    responses={
        404: {"model": ErrorDetailResponse, "description": "Resume or version not found."},
        422: {"model": ErrorDetailResponse, "description": "Invalid ID or update payload."},
        503: {"model": ErrorDetailResponse, "description": "Database persistence is not configured."},
    },
)
def update_saved_resume_version(
    payload: ResumeVersionUpdateRequest,
    resume_id: UUID = ApiPath(..., description="UUID of the resume document."),
    version_id: UUID = ApiPath(..., description="UUID of the saved resume version."),
    db: Session = Depends(get_db),
) -> ResumeVersionDetailResponse:
    """Update a previously saved tailored resume version in place."""
    updated = update_resume_version(db, resume_id, version_id, payload)
    return ResumeVersionDetailResponse(
        success=True,
        message=f"Updated resume version v{updated.version_number}",
        data=updated,
    )


@router.delete(
    "/{resume_id}/versions/{version_id}",
    response_model=ResumeVersionDeleteResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete a saved resume version",
    description=(
        "Deletes a saved version without renumbering remaining or future historical versions."
    ),
    responses={
        404: {"model": ErrorDetailResponse, "description": "Resume or version not found."},
        422: {"model": ErrorDetailResponse, "description": "Invalid resume ID or version ID."},
        503: {"model": ErrorDetailResponse, "description": "Database persistence is not configured."},
    },
)
def remove_resume_version(
    resume_id: UUID = ApiPath(..., description="UUID of the resume document."),
    version_id: UUID = ApiPath(..., description="UUID of the saved resume version."),
    db: Session = Depends(get_db),
) -> ResumeVersionDeleteResponse:
    """Delete a saved resume version transactionally."""
    deleted = delete_resume_version(db, resume_id, version_id)
    return ResumeVersionDeleteResponse(
        success=True,
        message=f"Deleted resume version v{deleted.deleted_version_number}",
        data=deleted,
    )


@router.get(
    "/{resume_id}/versions/{version_id}/export-pdf",
    status_code=status.HTTP_200_OK,
    summary="Export a saved resume version as an ATS-friendly PDF",
    description=(
        "Generates an in-memory PDF directly from a persisted resume version's stored "
        "content using ReportLab without requiring unsaved preview state or storing PDFs."
    ),
    responses={
        200: {"content": {"application/pdf": {}}, "description": "Downloadable version PDF."},
        404: {"model": ErrorDetailResponse, "description": "Resume or version not found."},
        422: {"model": ErrorDetailResponse, "description": "Invalid resume ID or version ID."},
        500: {"model": ErrorDetailResponse, "description": "Unexpected error generating PDF."},
        503: {"model": ErrorDetailResponse, "description": "Database persistence is not configured."},
    },
)
def export_saved_version_pdf(
    resume_id: UUID = ApiPath(..., description="UUID of the resume document."),
    version_id: UUID = ApiPath(..., description="UUID of the saved resume version."),
    upload_dir: Path = Depends(get_upload_dir),
    db: Session = Depends(get_db),
) -> Response:
    """Generate and stream an in-memory PDF for a stored resume version."""
    version = get_resume_version(db, resume_id, version_id)
    effective_draft = _try_enrich_header_from_source_pdf(
        version.draft,
        resume_id,
        upload_dir,
        db,
    )

    try:
        pdf_bytes = generate_tailored_resume_pdf(effective_draft)
    except PDFGenerationError as exc:
        logger.exception("Failed to generate PDF for saved resume version.")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate PDF for saved resume version.",
        ) from exc

    safe_filename = f"tailored_resume_v{version.version_number}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_filename}"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
