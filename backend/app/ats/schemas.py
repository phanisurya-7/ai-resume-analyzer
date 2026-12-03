from typing import Literal

from pydantic import BaseModel, Field

from app.job_description.schemas import JobDescriptionAnalyzeRequest

ATSScoreRequest = JobDescriptionAnalyzeRequest

ScoreLabel = Literal["Excellent", "Good", "Fair", "Needs Improvement"]


class ATSComponentScore(BaseModel):
    """Breakdown for a single weighted component in the ATS-style score."""

    component: str = Field(..., description="Machine-readable component identifier.")
    label: str = Field(..., description="Human-readable component name.")
    base_weight: float = Field(..., ge=0.0, le=100.0, description="Configured default weight.")
    effective_weight: float = Field(
        ...,
        ge=0.0,
        le=100.0,
        description="Weight after proportional redistribution across applicable categories.",
    )
    raw_percentage: float | None = Field(
        default=None,
        ge=0.0,
        le=100.0,
        description="Component score percentage (0-100), or null if no JD requirements apply.",
    )
    weighted_score: float = Field(
        ...,
        ge=0.0,
        le=100.0,
        description="Contribution to overall_score ((raw_percentage / 100) * effective_weight).",
    )
    applicable: bool = Field(
        ...,
        description="Whether this category had applicable requirements or checks.",
    )
    explanation: str = Field(..., description="Transparent calculation explanation.")


class ATSScoreData(BaseModel):
    """Detailed, evidence-based ATS-style evaluation payload."""

    resume_id: str = Field(..., description="UUID of the evaluated resume.")
    filename: str = Field(..., description="Sanitized original filename.")
    overall_score: float = Field(
        ...,
        ge=0.0,
        le=100.0,
        description="Overall ATS-style score bounded between 0 and 100.",
    )
    score_label: ScoreLabel = Field(
        ...,
        description="Qualitative band derived from overall_score thresholds.",
    )
    score_thresholds: dict[str, str] = Field(
        default_factory=dict,
        description="Threshold ranges defining each score label.",
    )
    components: list[ATSComponentScore] = Field(
        default_factory=list,
        description="Per-component weights, raw percentages, and weighted contributions.",
    )
    matched_requirements: list[str] = Field(
        default_factory=list,
        description="JD skills and qualifications explicitly verified in the resume.",
    )
    missing_requirements: list[str] = Field(
        default_factory=list,
        description="JD skills not matched in the resume.",
    )
    unverified_requirements: list[str] = Field(
        default_factory=list,
        description="JD qualifications marked not_verified due to insufficient resume evidence.",
    )
    strengths: list[str] = Field(
        default_factory=list,
        description="Observed resume strengths supported by extracted evidence.",
    )
    improvement_recommendations: list[str] = Field(
        default_factory=list,
        description="Actionable, evidence-grounded recommendations to improve alignment.",
    )
    score_explanation: str = Field(
        ...,
        description="Narrative explanation of weight handling, redistribution, and evidence rules.",
    )
    disclaimer: str = Field(
        ...,
        description="Explicit notice clarifying this is a project-specific deterministic score.",
    )


class ATSScoreResponse(BaseModel):
    """Standard API response for POST /api/v1/resumes/{resume_id}/ats-score."""

    success: bool = Field(default=True, description="Whether ATS-style scoring succeeded.")
    message: str = Field(
        default="ATS-style score calculated successfully",
        description="Human-readable outcome message.",
    )
    data: ATSScoreData = Field(..., description="Explainable ATS-style score breakdown.")
