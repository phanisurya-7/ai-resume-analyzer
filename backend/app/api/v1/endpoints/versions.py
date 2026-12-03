"""Resume version management and saved-version PDF export endpoints.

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
    HTTPException,
    Path as ApiPath,
    Response,
    status,
)
from sqlalchemy.orm import Session

from app.api.v1.resume_helpers import (
    _extract_optional_header_contact,
    _resolve_and_extract_resume,
    get_upload_dir,
)
from app.api.v1.schemas import ErrorDetailResponse
from app.db.session import get_db
from app.pdf_generation.generator import PDFGenerationError, generate_tailored_resume_pdf
from app.pdf_generation.schemas import TailoredResumePdfExportRequest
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
    get_resume_version,
    list_resume_versions,
    update_resume_version,
)

logger = logging.getLogger(__name__)

router = APIRouter()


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
