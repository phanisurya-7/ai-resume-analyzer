from typing import Literal

from pydantic import BaseModel, Field, field_validator

MAX_JOB_DESCRIPTION_LENGTH = 20_000


class JobDescriptionAnalyzeRequest(BaseModel):
    """Request body for POST /api/v1/job-descriptions/analyze."""

    job_description_text: str = Field(
        ...,
        description="Plain text of the target job description to analyze.",
    )

    @field_validator("job_description_text")
    @classmethod
    def validate_job_description_text(cls, value: str) -> str:
        """Ensure job description text is non-empty and within length bounds."""
        if not value or not value.strip():
            raise ValueError("Job description text must not be empty.")
        if len(value) > MAX_JOB_DESCRIPTION_LENGTH:
            raise ValueError(
                f"Job description text must not exceed {MAX_JOB_DESCRIPTION_LENGTH} characters."
            )
        return value


class JobDescriptionSection(BaseModel):
    """Detected section from a job description."""

    section_name: str = Field(..., description="Canonical JD section identifier.")
    heading: str = Field(..., description="Detected heading text from the JD.")
    content: str = Field(..., description="Normalized section content.")


class JobDescriptionSkill(BaseModel):
    """Technical or soft skill extracted from a job description."""

    name: str = Field(..., description="Canonical skill name.")
    category: str = Field(..., description="Skill category identifier.")
    requirement_level: Literal["required", "preferred"] = Field(
        ...,
        description="Whether the skill was stated as required or preferred.",
    )
    source_sections: list[str] = Field(
        default_factory=list,
        description="JD sections where the skill was explicitly mentioned.",
    )


class ExperienceRequirement(BaseModel):
    """Explicit years-of-experience or experience statement from a JD."""

    requirement_text: str = Field(..., description="Original experience statement.")
    minimum_years: int | None = Field(
        default=None,
        ge=0,
        description="Explicit minimum years required, if stated.",
    )
    maximum_years: int | None = Field(
        default=None,
        ge=0,
        description="Explicit maximum years in a range, if stated.",
    )
    is_preferred: bool = Field(
        default=False,
        description="Whether the experience requirement was marked as preferred/bonus.",
    )


class JobDescriptionAnalysisData(BaseModel):
    """Structured deterministic analysis of a job description."""

    normalized_text: str = Field(..., description="Whitespace-normalized JD text.")
    character_count: int = Field(..., ge=0, description="Length of normalized JD text.")
    detected_sections: list[JobDescriptionSection] = Field(
        default_factory=list,
        description="Ordered list of recognized JD sections.",
    )
    required_technical_skills: list[JobDescriptionSkill] = Field(
        default_factory=list,
        description="Technical skills explicitly stated as required.",
    )
    preferred_technical_skills: list[JobDescriptionSkill] = Field(
        default_factory=list,
        description="Technical skills explicitly stated as preferred or nice-to-have.",
    )
    required_soft_skills: list[JobDescriptionSkill] = Field(
        default_factory=list,
        description="Soft skills explicitly stated as required.",
    )
    preferred_soft_skills: list[JobDescriptionSkill] = Field(
        default_factory=list,
        description="Soft skills explicitly stated as preferred or nice-to-have.",
    )
    responsibilities: list[str] = Field(
        default_factory=list,
        description="Extracted responsibility items.",
    )
    experience_requirements: list[ExperienceRequirement] = Field(
        default_factory=list,
        description="Explicitly stated experience requirements.",
    )
    education_requirements: list[str] = Field(
        default_factory=list,
        description="Explicitly stated education requirements.",
    )
    certification_requirements: list[str] = Field(
        default_factory=list,
        description="Explicitly stated certification requirements.",
    )


class JobDescriptionAnalysisResponse(BaseModel):
    """Standard API response for POST /api/v1/job-descriptions/analyze."""

    success: bool = Field(default=True, description="Whether JD analysis succeeded.")
    message: str = Field(
        default="Job description analyzed successfully",
        description="Human-readable outcome message.",
    )
    data: JobDescriptionAnalysisData = Field(
        ...,
        description="Structured requirements extracted from the job description.",
    )
