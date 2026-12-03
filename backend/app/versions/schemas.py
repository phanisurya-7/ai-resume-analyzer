"""Pydantic schemas for persistent resume version CRUD and retrieval."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictStr, field_validator

from app.core.text_utils import clean_optional_multiline, clean_optional_single_line
from app.pdf_generation.schemas import TailoredResumePdfExportRequest

MAX_JOB_TITLE_LENGTH = 200
MAX_COMPANY_NAME_LENGTH = 200
MAX_JD_SNAPSHOT_LENGTH = 20000

ReviewStatusLiteral = Literal["pending_user_review", "approved_by_user"]


class _BaseVersionPayload(BaseModel):
    """Shared validated payload fields for saving or updating a resume version."""

    model_config = ConfigDict(extra="forbid")

    draft: TailoredResumePdfExportRequest
    job_title: StrictStr | None = Field(default=None, max_length=MAX_JOB_TITLE_LENGTH)
    company_name: StrictStr | None = Field(default=None, max_length=MAX_COMPANY_NAME_LENGTH)
    job_description_snapshot: StrictStr | None = Field(
        default=None,
        max_length=MAX_JD_SNAPSHOT_LENGTH,
    )
    ats_score: float | None = Field(
        default=None,
        ge=0.0,
        le=100.0,
        allow_inf_nan=False,
    )
    review_status: ReviewStatusLiteral = Field(default="pending_user_review")

    @field_validator("job_title", "company_name")
    @classmethod
    def validate_short_metadata(cls, value: str | None) -> str | None:
        return clean_optional_single_line(value)

    @field_validator("job_description_snapshot")
    @classmethod
    def validate_jd_snapshot(cls, value: str | None) -> str | None:
        return clean_optional_multiline(value)

    @field_validator("ats_score", mode="before")
    @classmethod
    def reject_boolean_or_string_ats_score(cls, value: object) -> object:
        if isinstance(value, bool) or (
            value is not None and not isinstance(value, (int, float))
        ):
            raise ValueError("ATS score must be a numeric value between 0 and 100.")
        return value

    @field_validator("ats_score")
    @classmethod
    def round_ats_score(cls, value: float | None) -> float | None:
        if value is None:
            return None
        return round(float(value), 2)


class ResumeVersionCreateRequest(_BaseVersionPayload):
    """Request payload for POST /api/v1/resumes/{resume_id}/versions."""


class ResumeVersionUpdateRequest(_BaseVersionPayload):
    """Request payload for PUT /api/v1/resumes/{resume_id}/versions/{version_id}."""


class ResumeVersionSummaryItem(BaseModel):
    """Lightweight version summary returned when listing resume versions."""

    id: str
    resume_document_id: str
    version_number: int
    job_title: str | None = None
    company_name: str | None = None
    ats_score: float | None = None
    review_status: ReviewStatusLiteral
    created_at: datetime
    updated_at: datetime


class ResumeVersionListData(BaseModel):
    """Collection payload returned by GET /api/v1/resumes/{resume_id}/versions."""

    resume_id: str
    original_filename: str
    source_file_available: bool
    total_versions: int
    versions: list[ResumeVersionSummaryItem] = Field(default_factory=list)


class ResumeVersionListResponse(BaseModel):
    """Standard API envelope for listing resume versions."""

    success: bool = True
    message: str = "Resume versions retrieved successfully"
    data: ResumeVersionListData


class ResumeVersionDetailData(BaseModel):
    """Complete stored resume version record including editable draft JSON."""

    id: str
    resume_document_id: str
    version_number: int
    job_title: str | None = None
    company_name: str | None = None
    job_description_snapshot: str | None = None
    ats_score: float | None = None
    review_status: ReviewStatusLiteral
    draft: TailoredResumePdfExportRequest
    created_at: datetime
    updated_at: datetime


class ResumeVersionDetailResponse(BaseModel):
    """Standard API envelope for single resume version create/get/update."""

    success: bool = True
    message: str = "Resume version saved successfully"
    data: ResumeVersionDetailData


class ResumeVersionDeleteData(BaseModel):
    """Confirmation payload returned after deleting a saved resume version."""

    resume_id: str
    deleted_version_id: str
    deleted_version_number: int


class ResumeVersionDeleteResponse(BaseModel):
    """Standard API envelope for deleting a saved resume version."""

    success: bool = True
    message: str = "Resume version deleted successfully"
    data: ResumeVersionDeleteData
