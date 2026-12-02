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


class DetectedSection(BaseModel):
    """Single detected resume section with extracted original content."""

    section_name: str = Field(..., description="Canonical snake_case section identifier.")
    heading: str = Field(..., description="Detected heading text from the resume.")
    content: str = Field(..., description="Original section content preserved verbatim.")
    confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Heading detection confidence score between 0.0 and 1.0.",
    )


class SectionDetectionResult(BaseModel):
    """Result returned by the deterministic section detection engine."""

    detected_sections: list[DetectedSection] = Field(
        default_factory=list,
        description="Ordered list of recognized sections with extracted content.",
    )
    missing_sections: list[str] = Field(
        default_factory=list,
        description="Canonical section identifiers not found in the resume.",
    )


class ResumeSectionsData(BaseModel):
    """Section detection payload returned by the sections API endpoint."""

    resume_id: str = Field(..., description="Unique identifier of the uploaded resume.")
    detected_sections: list[DetectedSection] = Field(
        default_factory=list,
        description="Ordered list of detected resume sections.",
    )
    missing_sections: list[str] = Field(
        default_factory=list,
        description="Canonical section names missing from the resume.",
    )


class ResumeSectionsResponse(BaseModel):
    """Standard API response for POST /api/v1/resumes/{resume_id}/sections."""

    success: bool = Field(default=True, description="Whether section detection succeeded.")
    message: str = Field(
        default="Resume sections detected successfully",
        description="Human-readable section detection outcome message.",
    )
    data: ResumeSectionsData = Field(
        ...,
        description="Detected and missing resume sections.",
    )


class ExtractedSkill(BaseModel):
    """Single canonical skill extracted deterministically from resume sections."""

    name: str = Field(..., description="Normalized canonical skill name.")
    category: str = Field(..., description="Skill category identifier.")
    source_sections: list[str] = Field(
        default_factory=list,
        description="Resume section names where the skill was explicitly matched.",
    )
    confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description=(
            "Deterministic confidence score: 1.0 when matched in a dedicated skills "
            "section, 0.95 across multiple experience/project sections, 0.9 in a single "
            "experience/project section."
        ),
    )


class SkillExtractionResult(BaseModel):
    """Structured technical and soft skills extracted from resume sections."""

    technical_skills: list[ExtractedSkill] = Field(
        default_factory=list,
        description="Deduplicated list of matched technical skills.",
    )
    soft_skills: list[ExtractedSkill] = Field(
        default_factory=list,
        description="Deduplicated list of matched soft skills.",
    )


class ResumeSkillsData(BaseModel):
    """Skill extraction payload returned by the skills API endpoint."""

    resume_id: str = Field(..., description="Unique identifier of the uploaded resume.")
    technical_skills: list[ExtractedSkill] = Field(
        default_factory=list,
        description="Extracted technical skills.",
    )
    soft_skills: list[ExtractedSkill] = Field(
        default_factory=list,
        description="Extracted soft skills.",
    )
    total_skills: int = Field(
        default=0,
        ge=0,
        description="Total count of extracted technical and soft skills.",
    )


class ResumeSkillsResponse(BaseModel):
    """Standard API response for POST /api/v1/resumes/{resume_id}/skills."""

    success: bool = Field(default=True, description="Whether skill extraction succeeded.")
    message: str = Field(
        default="Resume skills extracted successfully",
        description="Human-readable skill extraction outcome message.",
    )
    data: ResumeSkillsData = Field(
        ...,
        description="Extracted technical and soft skills.",
    )


class DocumentMetrics(BaseModel):
    """Deterministic document and extraction summary metrics for a resume."""

    page_count: int = Field(..., ge=0, description="Total number of pages in the resume.")
    character_count: int = Field(..., ge=0, description="Total extracted character count.")
    total_detected_sections: int = Field(
        ...,
        ge=0,
        description="Count of canonical resume sections detected.",
    )
    total_technical_skills: int = Field(
        ...,
        ge=0,
        description="Count of unique technical skills extracted.",
    )
    total_soft_skills: int = Field(
        ...,
        ge=0,
        description="Count of unique soft skills extracted.",
    )


class ResumeAnalysisData(BaseModel):
    """Unified deterministic resume analysis payload."""

    resume_id: str = Field(..., description="Unique identifier of the uploaded resume.")
    filename: str = Field(..., description="Sanitized original filename.")
    document_metrics: DocumentMetrics = Field(
        ...,
        description="Basic document and extraction counts.",
    )
    detected_sections: list[DetectedSection] = Field(
        default_factory=list,
        description="Ordered list of detected resume sections.",
    )
    missing_sections: list[str] = Field(
        default_factory=list,
        description="Canonical section names missing from the resume.",
    )
    technical_skills: list[ExtractedSkill] = Field(
        default_factory=list,
        description="Deduplicated technical skills extracted from resume sections.",
    )
    soft_skills: list[ExtractedSkill] = Field(
        default_factory=list,
        description="Deduplicated soft skills extracted from resume sections.",
    )
    total_skills: int = Field(
        default=0,
        ge=0,
        description="Combined count of extracted technical and soft skills.",
    )


class ResumeAnalysisResponse(BaseModel):
    """Standard API response for POST /api/v1/resumes/{resume_id}/analyze."""

    success: bool = Field(default=True, description="Whether resume analysis succeeded.")
    message: str = Field(
        default="Resume analyzed successfully",
        description="Human-readable analysis outcome message.",
    )
    data: ResumeAnalysisData = Field(
        ...,
        description="Unified deterministic resume analysis result.",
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
