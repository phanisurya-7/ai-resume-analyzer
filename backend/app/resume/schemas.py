from typing import Literal

from pydantic import BaseModel, Field


class UploadedResumeData(BaseModel):
    """Metadata returned after a resume PDF is securely stored."""

    resume_id: str = Field(..., description="Server-generated unique resume UUID.")
    filename: str = Field(..., description="Sanitized original filename.")
    file_size: int = Field(..., ge=1, description="Uploaded file size in bytes.")
    content_type: Literal["application/pdf"] = Field(
        default="application/pdf",
        description="Validated MIME content type.",
    )
    status: Literal["uploaded"] = Field(
        default="uploaded",
        description="Current processing status of the uploaded resume.",
    )


class ResumeUploadResponse(BaseModel):
    """Standard API response for POST /api/v1/resumes/upload."""

    success: bool = Field(default=True, description="Whether the upload succeeded.")
    message: str = Field(
        default="Resume uploaded successfully",
        description="Human-readable upload outcome message.",
    )
    data: UploadedResumeData = Field(
        ...,
        description="Metadata for the stored resume file.",
    )


class ExtractedResumeData(BaseModel):
    """Extracted text payload returned by the resume extraction endpoint."""

    resume_id: str = Field(..., description="Unique identifier of the uploaded resume.")
    filename: str = Field(..., description="Sanitized original filename.")
    page_count: int = Field(..., ge=1, description="Number of pages processed in the PDF.")
    character_count: int = Field(
        ...,
        ge=1,
        description="Total character count of the normalized extracted text.",
    )
    extracted_text: str = Field(
        ...,
        description="Normalized plain text extracted from the PDF resume.",
    )


class ResumeExtractionResponse(BaseModel):
    """Standard API response for POST /api/v1/resumes/{resume_id}/extract."""

    success: bool = Field(default=True, description="Whether text extraction succeeded.")
    message: str = Field(
        default="Resume text extracted successfully",
        description="Human-readable extraction outcome message.",
    )
    data: ExtractedResumeData = Field(
        ...,
        description="Extracted text and document statistics.",
    )


class ResumeValidationResult(BaseModel):
    """Schema representing the outcome of resume file validation."""

    is_valid: bool = Field(..., description="Whether the uploaded file passed validation.")
    filename: str = Field(..., description="Sanitized original filename.")
    file_extension: str = Field(..., description="Normalized lowercase file extension.")
    file_size_bytes: int = Field(..., ge=0, description="Uploaded file size in bytes.")
    message: str | None = Field(
        default=None,
        description="Optional validation detail or error message.",
    )


class ExtractedResumeMetadata(BaseModel):
    """Metadata produced after inspecting a resume PDF document."""

    page_count: int = Field(default=0, ge=0, description="Total number of PDF pages.")
    character_count: int = Field(
        default=0,
        ge=0,
        description="Total number of extracted characters.",
    )


class ResumeExtractionResult(BaseModel):
    """Structured result containing extracted resume text and document metadata."""

    filename: str = Field(..., description="Original uploaded filename.")
    raw_text: str = Field(
        default="",
        description="Plain text extracted from the PDF resume.",
    )
    metadata: ExtractedResumeMetadata = Field(
        default_factory=ExtractedResumeMetadata,
        description="Document-level extraction statistics.",
    )
