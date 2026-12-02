from pydantic import BaseModel, Field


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
    """Placeholder contract for extracted resume text and document metadata."""

    filename: str = Field(..., description="Original uploaded filename.")
    raw_text: str = Field(
        default="",
        description="Plain text extracted from the PDF resume.",
    )
    metadata: ExtractedResumeMetadata = Field(
        default_factory=ExtractedResumeMetadata,
        description="Document-level extraction statistics.",
    )
