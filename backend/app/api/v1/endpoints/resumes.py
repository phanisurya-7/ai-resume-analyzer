"""Resume upload, text extraction, and section detection endpoints.

NOTE: Authentication is not implemented yet. These endpoints are intended for
local development only and must be protected with authentication and rate limiting
before any public deployment.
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
    UploadFile,
    status,
)
from pydantic import BaseModel

from app.ats.schemas import ATSScoreRequest, ATSScoreResponse
from app.ats.scorer import calculate_ats_score
from app.core.config import settings
from app.job_description.parser import (
    JobDescriptionValidationError,
    analyze_job_description,
)
from app.job_description.schemas import JobDescriptionAnalysisData
from app.matching.matcher import match_resume_to_job
from app.matching.schemas import ResumeMatchData, ResumeMatchRequest, ResumeMatchResponse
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
) -> tuple[str, ResumeMetadataRecord, ResumeExtractionResult]:
    """Resolve stored PDF safely via registry and extract its text using existing service."""
    resume_id_str = str(resume_id)
    record = resume_registry.get(resume_id_str)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Resume not found.",
        )

    resolved_dir = upload_dir.resolve()
    target_path = (resolved_dir / record.stored_filename).resolve()
    if target_path.parent != resolved_dir or not target_path.is_file():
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
        "Development-only endpoint (authentication will be added in a later phase)."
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
) -> ResumeUploadResponse:
    """Validate and store a PDF resume upload."""
    try:
        stored_resume = await validate_and_store_resume(
            file=file,
            upload_dir=upload_dir,
        )
        # Temporary Phase 3 in-memory metadata registration (replaced by DB in later phase).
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
) -> ResumeExtractionResponse:
    """Extract readable text and metadata from a previously uploaded PDF resume."""
    resume_id_str, record, extraction = _resolve_and_extract_resume(
        resume_id=resume_id,
        upload_dir=upload_dir,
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
) -> ResumeSectionsResponse:
    """Extract text from a stored resume PDF and detect its structured sections."""
    resume_id_str, _record, extraction = _resolve_and_extract_resume(
        resume_id=resume_id,
        upload_dir=upload_dir,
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
) -> ResumeSkillsResponse:
    """Extract technical and soft skills from a stored PDF resume."""
    resume_id_str, _record, extraction = _resolve_and_extract_resume(
        resume_id=resume_id,
        upload_dir=upload_dir,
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
) -> ResumeAnalysisResponse:
    """Run unified deterministic analysis on a stored PDF resume."""
    resume_id_str, record, extraction = _resolve_and_extract_resume(
        resume_id=resume_id,
        upload_dir=upload_dir,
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
) -> ResumeMatchResponse:
    """Compare an analyzed stored resume against parsed job description requirements."""
    _, _, _, match_result = _run_resume_jd_matching_pipeline(
        resume_id=resume_id,
        upload_dir=upload_dir,
        job_description_text=payload.job_description_text,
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
) -> ATSScoreResponse:
    """Calculate a transparent ATS-style score for a stored PDF resume against a JD."""
    extraction, resume_analysis, jd_analysis, match_result = _run_resume_jd_matching_pipeline(
        resume_id=resume_id,
        upload_dir=upload_dir,
        job_description_text=payload.job_description_text,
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
) -> RecommendationsResponse:
    """Generate actionable, evidence-based recommendations for a stored PDF resume."""
    extraction, resume_analysis, jd_analysis, match_result = _run_resume_jd_matching_pipeline(
        resume_id=resume_id,
        upload_dir=upload_dir,
        job_description_text=payload.job_description_text,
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
) -> TailoredResumeResponse:
    """Create deterministic, fact-preserving tailored resume content for a target JD."""
    extraction, resume_analysis, jd_analysis, match_result = _run_resume_jd_matching_pipeline(
        resume_id=resume_id,
        upload_dir=upload_dir,
        job_description_text=payload.job_description_text,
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
