"""Resume upload endpoints.

NOTE: Authentication is not implemented yet. This endpoint is intended for local
development only and must be protected with authentication and rate limiting
before any public deployment.
"""

from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel

from app.core.config import settings
from app.resume.schemas import ResumeUploadResponse
from app.resume.validators import ResumeUploadError, validate_and_store_resume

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
        return ResumeUploadResponse(
            success=True,
            message="Resume uploaded successfully",
            data=stored_resume,
        )
    except ResumeUploadError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.detail) from exc
    finally:
        await file.close()
