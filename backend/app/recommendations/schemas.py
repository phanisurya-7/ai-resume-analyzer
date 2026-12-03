from typing import Literal

from pydantic import BaseModel, Field

from app.job_description.schemas import JobDescriptionAnalyzeRequest

RecommendationsRequest = JobDescriptionAnalyzeRequest

RecommendationPriority = Literal["high", "medium", "low"]
RecommendationCategory = Literal[
    "missing_required_skills",
    "preferred_skills",
    "resume_structure",
    "qualification_evidence",
    "contact_and_readability",
    "content_clarity",
]


class RecommendationItem(BaseModel):
    """Single actionable, evidence-based resume improvement recommendation."""

    recommendation_id: str = Field(..., description="Unique deterministic recommendation identifier.")
    category: RecommendationCategory = Field(..., description="Recommendation category.")
    priority: RecommendationPriority = Field(..., description="Priority level (high, medium, low).")
    title: str = Field(..., description="Concise recommendation headline.")
    explanation: str = Field(..., description="Why this gap or signal matters based on evidence.")
    suggested_action: str = Field(
        ...,
        description="Honest, non-fabricating action the candidate can consider.",
    )
    evidence_source: str = Field(
        ...,
        description="Resume section or job description requirement supporting this recommendation.",
    )
    requires_user_confirmation: bool = Field(
        ...,
        description="Whether applying this suggestion requires user confirmation of genuine experience.",
    )


class PriorityCounts(BaseModel):
    """Breakdown of recommendations by priority level."""

    high: int = Field(default=0, ge=0)
    medium: int = Field(default=0, ge=0)
    low: int = Field(default=0, ge=0)


class RecommendationsData(BaseModel):
    """Structured recommendations payload returned by the recommendations endpoint."""

    resume_id: str = Field(..., description="UUID of the evaluated resume.")
    filename: str = Field(..., description="Sanitized original resume filename.")
    recommendations: list[RecommendationItem] = Field(
        default_factory=list,
        description="Ordered list of deterministic recommendations.",
    )
    total_recommendations: int = Field(default=0, ge=0, description="Total number of recommendations.")
    priority_counts: PriorityCounts = Field(
        default_factory=PriorityCounts,
        description="Counts of high, medium, and low priority recommendations.",
    )


class RecommendationsResponse(BaseModel):
    """Standard API response for POST /api/v1/resumes/{resume_id}/recommendations."""

    success: bool = Field(default=True, description="Whether recommendation generation succeeded.")
    message: str = Field(
        default="Resume recommendations generated successfully",
        description="Human-readable outcome message.",
    )
    data: RecommendationsData = Field(..., description="Generated recommendations and priority counts.")
