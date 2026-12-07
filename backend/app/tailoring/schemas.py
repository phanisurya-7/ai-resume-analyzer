from typing import Literal

from pydantic import BaseModel, Field

from app.job_description.schemas import JobDescriptionAnalyzeRequest

TailorResumeRequest = JobDescriptionAnalyzeRequest

TailoringStatus = Literal["rewritten", "retained", "insufficient_evidence"]
GenerationMode = Literal["deterministic", "ai_assisted", "mixed"]
SectionGenerationMethod = Literal[
    "ai_assisted",
    "deterministic",
    "deterministic_fallback",
    "not_applicable",
]


class TailoredSummary(BaseModel):
    """Job-specific professional summary derived strictly from verified resume data."""

    original_text: str | None = Field(
        default=None,
        description="Original summary or objective text from the resume, if present.",
    )
    tailored_text: str | None = Field(
        default=None,
        description="Tailored summary text, or null when evidence is insufficient.",
    )
    status: TailoringStatus = Field(
        ...,
        description="Whether the summary was rewritten, retained, or lacked sufficient evidence.",
    )
    source_sections: list[str] = Field(
        default_factory=list,
        description="Original resume sections used as evidence.",
    )
    change_explanation: str = Field(..., description="Explanation of tailoring decision.")
    requires_user_review: bool = Field(default=True)


class TailoredSkillItem(BaseModel):
    """Existing verified resume skill prioritized for target JD alignment."""

    name: str
    category: str
    is_jd_match: bool
    requirement_level: Literal["required", "preferred"] | None = None
    source_sections: list[str] = Field(default_factory=list)


class TailoredSkillsSection(BaseModel):
    """Prioritized existing skills alongside unadded missing JD skills."""

    prioritized_technical_skills: list[TailoredSkillItem] = Field(default_factory=list)
    prioritized_soft_skills: list[TailoredSkillItem] = Field(default_factory=list)
    excluded_missing_jd_skills: list[str] = Field(
        default_factory=list,
        description="JD skills not present on the resume and intentionally NOT added.",
    )
    status: TailoringStatus
    source_sections: list[str] = Field(default_factory=list)
    change_explanation: str
    requires_user_review: bool = Field(default=True)


class TailoredBullet(BaseModel):
    """Single experience or project bullet with traceability and review status."""

    original_text: str
    tailored_text: str
    status: Literal["rewritten", "retained"]
    source_section: str
    matched_jd_skills: list[str] = Field(default_factory=list)
    change_explanation: str
    requires_user_review: bool = Field(default=True)


class TailoredExperienceEntry(BaseModel):
    """Grouped work/internship entry with prioritized and clarified bullets."""

    header: str | None = Field(
        default=None,
        description="Original role/company/date line when present.",
    )
    source_section: str
    matched_jd_skills: list[str] = Field(default_factory=list)
    bullets: list[TailoredBullet] = Field(default_factory=list)
    requires_user_review: bool = Field(default=True)


class TailoredProjectItem(BaseModel):
    """Existing resume project prioritized by JD relevance while preserving facts."""

    project_title: str
    original_text: str
    tailored_text: str
    technologies_mentioned: list[str] = Field(default_factory=list)
    matched_jd_skills: list[str] = Field(default_factory=list)
    status: Literal["rewritten", "retained"]
    source_section: str = "projects"
    change_explanation: str
    requires_user_review: bool = Field(default=True)


class PreservedSectionItem(BaseModel):
    """Factual section preserved verbatim without inference."""

    section_name: str
    original_content: str | None = None
    tailored_content: str | None = None
    status: Literal["retained", "insufficient_evidence"]
    source_section: str | None = None
    change_explanation: str
    requires_user_review: bool = Field(default=True)


class TailoringGenerationMetadata(BaseModel):
    """Per-section generation provenance for a tailored resume draft."""

    mode: GenerationMode = Field(
        default="deterministic",
        description="Overall tailoring mode: deterministic, ai_assisted, or mixed.",
    )
    summary: SectionGenerationMethod = Field(
        default="deterministic",
        description="Generation method used for the professional summary.",
    )
    experience_bullets: SectionGenerationMethod = Field(
        default="deterministic",
        description="Generation method used for experience and internship bullets.",
    )
    deterministic_sections: list[str] = Field(
        default_factory=lambda: [
            "skills",
            "projects",
            "education",
            "certifications",
        ],
        description="Sections always processed deterministically without AI rewriting.",
    )


class TailoredResumeData(BaseModel):
    """Complete structured tailored resume draft grounded in verified evidence."""

    resume_id: str
    filename: str
    review_required: bool = Field(default=True)
    review_status: Literal["pending_user_review"] = Field(default="pending_user_review")
    summary: TailoredSummary
    skills: TailoredSkillsSection
    experience_status: TailoringStatus
    experience_entries: list[TailoredExperienceEntry] = Field(default_factory=list)
    projects_status: TailoringStatus
    projects: list[TailoredProjectItem] = Field(default_factory=list)
    education: PreservedSectionItem
    certifications: PreservedSectionItem
    change_explanations: list[str] = Field(default_factory=list)
    source_evidence_sections: list[str] = Field(default_factory=list)
    generation_metadata: TailoringGenerationMetadata = Field(
        default_factory=TailoringGenerationMetadata,
        description="Structured generation provenance indicating AI-assisted vs. deterministic processing.",
    )
    disclaimer: str


class TailoredResumeResponse(BaseModel):
    """Standard API response for POST /api/v1/resumes/{resume_id}/tailor."""

    success: bool = Field(default=True)
    message: str = Field(default="Resume tailored successfully for target job description")
    data: TailoredResumeData
