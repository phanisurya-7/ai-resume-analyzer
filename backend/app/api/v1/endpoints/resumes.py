"""Resume upload and text extraction endpoints.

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

from app.core.config import settings
from app.resume.pdf_extractor import PDFExtractionError, extract_text_from_pdf
from app.resume.registry import ResumeMetadataRecord, resume_registry
from app.resume.schemas import (
    ExtractedResumeData,
    ResumeExtractionResponse,
    ResumeUploadResponse,
)
from app.resume.validators import ResumeUploadError, validate_and_store_resume

logger = logging.getLogger(__name__)

router = APIRouter()


class ErrorDetailResponse(BaseModel):
    """Standard FastAPI error payload."""

    detail: str


def get_upload_dir() -> Path:
    """Provide the configured private upload directory (overridable in tests)."""
    return settings.upload_path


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
            detail="An unexpected error occurred while extracting text from the resume.",
        ) from exc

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
