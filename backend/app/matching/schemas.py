from typing import Literal

from pydantic import BaseModel, Field

from app.job_description.schemas import JobDescriptionAnalyzeRequest

ResumeMatchRequest = JobDescriptionAnalyzeRequest

SkillType = Literal["technical", "soft"]
RequirementLevel = Literal["required", "preferred"]
QualificationStatus = Literal["matched", "not_verified"]


class MatchedSkill(BaseModel):
    """Job description skill explicitly supported by extracted resume skills."""

    name: str = Field(..., description="Canonical skill name.")
    category: str = Field(..., description="Skill category identifier.")
    requirement_level: RequirementLevel = Field(
        ...,
        description="Whether the skill was required or preferred in the job description.",
    )
    skill_type: SkillType = Field(..., description="Whether the skill is technical or soft.")
    resume_evidence_sections: list[str] = Field(
        default_factory=list,
        description="Resume sections containing explicit evidence of this skill.",
    )


class MissingSkill(BaseModel):
    """Job description skill not found among extracted resume skills."""

    name: str = Field(..., description="Canonical skill name.")
    category: str = Field(..., description="Skill category identifier.")
    requirement_level: RequirementLevel = Field(
        ...,
        description="Whether the skill was required or preferred in the job description.",
    )
    skill_type: SkillType = Field(..., description="Whether the skill is technical or soft.")


class QualificationComparison(BaseModel):
    """Comparison outcome for a non-skill JD qualification requirement."""

    qualification_type: Literal["education", "certification", "experience"] = Field(
        ...,
        description="Qualification category.",
    )
    requirement_text: str = Field(..., description="Requirement statement from the JD.")
    status: QualificationStatus = Field(
        ...,
        description="'matched' if explicit resume evidence exists, otherwise 'not_verified'.",
    )
    is_preferred: bool = Field(
        default=False,
        description="Whether the JD marked this qualification as preferred.",
    )
    evidence_section: str | None = Field(
        default=None,
        description="Resume section containing supporting evidence, if verified.",
    )
    evidence_excerpt: str | None = Field(
        default=None,
        description="Matching line from the resume supporting verification.",
    )
    reason: str = Field(..., description="Deterministic explanation for the comparison status.")


class MatchingMetrics(BaseModel):
    """Transparent skill matching counts and percentage metrics."""

    total_required_technical_skills: int = Field(..., ge=0)
    matched_required_technical_skills: int = Field(..., ge=0)
    total_preferred_technical_skills: int = Field(..., ge=0)
    matched_preferred_technical_skills: int = Field(..., ge=0)
    total_required_soft_skills: int = Field(..., ge=0)
    matched_required_soft_skills: int = Field(..., ge=0)
    total_preferred_soft_skills: int = Field(..., ge=0)
    matched_preferred_soft_skills: int = Field(..., ge=0)
    required_technical_match_percentage: float | None = Field(
        default=None,
        ge=0.0,
        le=100.0,
        description="Matched / total required technical skills * 100, or null if total is 0.",
    )
    preferred_technical_match_percentage: float | None = Field(
        default=None,
        ge=0.0,
        le=100.0,
        description="Matched / total preferred technical skills * 100, or null if total is 0.",
    )
    overall_skill_match_percentage: float | None = Field(
        default=None,
        ge=0.0,
        le=100.0,
        description="Total matched skills / total JD skills * 100, or null if total is 0.",
    )


class ResumeMatchData(BaseModel):
    """Structured resume-to-job-description skill and qualification comparison."""

    resume_id: str = Field(..., description="UUID of the uploaded resume.")
    filename: str = Field(..., description="Sanitized original resume filename.")
    matched_skills: list[MatchedSkill] = Field(
        default_factory=list,
        description="JD skills explicitly matched in the resume.",
    )
    missing_skills: list[MissingSkill] = Field(
        default_factory=list,
        description="JD skills not matched in the resume.",
    )
    qualification_comparisons: list[QualificationComparison] = Field(
        default_factory=list,
        description="Conservative comparison of education, certification, and experience requirements.",
    )
    metrics: MatchingMetrics = Field(..., description="Deterministic skill match counts and percentages.")
    overall_skill_match_percentage: float | None = Field(
        default=None,
        ge=0.0,
        le=100.0,
        description="Overall JD skill match percentage, or null when the JD states zero skills.",
    )


class ResumeMatchResponse(BaseModel):
    """Standard API response for POST /api/v1/resumes/{resume_id}/match."""

    success: bool = Field(default=True, description="Whether matching succeeded.")
    message: str = Field(
        default="Resume matched against job description successfully",
        description="Human-readable matching outcome message.",
    )
    data: ResumeMatchData = Field(..., description="Structured skill and qualification match result.")
