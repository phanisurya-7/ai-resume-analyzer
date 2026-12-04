"""Resume upload and analysis endpoints.

NOTE: Single-user / local-use application without built-in authentication.
Publicly hosted instances must be placed behind external access controls
(e.g., reverse-proxy authentication, network isolation, and rate limiting).
"""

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
from sqlalchemy.orm import Session

from app.api.v1.resume_helpers import (
    _resolve_and_extract_resume,
    # Temporarily re-exported for existing test dependency_overrides compatibility.
    get_upload_dir,
)
from app.api.v1.schemas import ErrorDetailResponse
from app.db.session import get_optional_db
from app.resume.analyzer import analyze_resume
from app.resume.registry import ResumeMetadataRecord, resume_registry
from app.resume.schemas import (
    ExtractedResumeData,
    ResumeAnalysisResponse,
    ResumeExtractionResponse,
    ResumeSectionsData,
    ResumeSectionsResponse,
    ResumeSkillsData,
    ResumeSkillsResponse,
    ResumeUploadResponse,
)
from app.resume.section_detector import detect_resume_sections
from app.resume.skill_extractor import extract_skills_from_sections
from app.resume.validators import ResumeUploadError, validate_and_store_resume
from app.usage import enforce_upload_rate_limit
from app.versions.service import persist_uploaded_resume_document

router = APIRouter()


@router.post(
    "/upload",
    response_model=ResumeUploadResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_upload_rate_limit)],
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
