"""Deterministic, evidence-based ATS recommendations engine."""

import re
from dataclasses import dataclass

from app.ats.schemas import ATSScoreData
from app.job_description.schemas import JobDescriptionAnalysisData
from app.matching.schemas import ResumeMatchData
from app.recommendations.schemas import (
    PriorityCounts,
    RecommendationCategory,
    RecommendationItem,
    RecommendationPriority,
    RecommendationsData,
)
from app.resume.schemas import ResumeAnalysisData

_REQUIRED_STRUCTURE_GROUPS: tuple[tuple[str, tuple[str, ...], RecommendationPriority], ...] = (
    ("Summary or Career Objective", ("professional_summary", "career_objective"), "medium"),
    ("Skills", ("technical_skills", "soft_skills"), "high"),
    ("Experience or Projects", ("work_experience", "internships", "projects"), "high"),
    ("Education", ("education",), "medium"),
)

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"(?:\+?\d[\d\s().-]{7,}\d)")

_BULLET_LINE_RE = re.compile(r"^(?:[•●▪◦‣∙·\-*]|\d+[.)])\s+(.+)$")
_WEAK_BULLET_PREFIX_RE = re.compile(
    r"^(?:responsible\s+for|helped\s+(?:with|to)?|assisted\s+(?:with|in|on)?|"
    r"worked\s+on|tasked\s+with|duties\s+included|involved\s+in|handled)\b",
    re.IGNORECASE,
)
_METRIC_SIGNAL_RE = re.compile(
    r"(?:\d+(?:\.\d+)?%|\$\s*\d+|\b\d+(?:\.\d+)?[kKmMbBxX]\b|"
    r"\b\d+\s*(?:ms|sec|seconds?|minutes?|hours?|days?|users?|clients?|customers?|"
    r"requests?|projects?|services?|teams?|engineers?|pipelines?|endpoints?)\b)",
    re.IGNORECASE,
)

_BULLET_SECTIONS = frozenset({"work_experience", "internships", "projects"})
_PRIORITY_ORDER: dict[RecommendationPriority, int] = {"high": 0, "medium": 1, "low": 2}


@dataclass(frozen=True)
class _DraftRecommendation:
    category: RecommendationCategory
    priority: RecommendationPriority
    title: str
    explanation: str
    suggested_action: str
    evidence_source: str
    requires_user_confirmation: bool


def _add_skill_recommendations(
    drafts: list[_DraftRecommendation],
    matching_result: ResumeMatchData,
) -> None:
    """Generate recommendations for missing required and preferred skills."""
    for missing in matching_result.missing_skills:
        if missing.requirement_level == "required":
            priority: RecommendationPriority = (
                "high" if missing.skill_type == "technical" else "medium"
            )
            drafts.append(
                _DraftRecommendation(
                    category="missing_required_skills",
                    priority=priority,
                    title=f"Address missing required skill: {missing.name}",
                    explanation=(
                        f"The job description lists {missing.name} as a required "
                        f"{missing.skill_type} skill, and it was not found in your "
                        "extracted resume skills."
                    ),
                    suggested_action=(
                        f"Add {missing.name} to your Skills or Work Experience section "
                        "only if you genuinely possess hands-on experience with it. "
                        "Do not list skills you have not used."
                    ),
                    evidence_source=f"JD required {missing.skill_type} skill: {missing.name}",
                    requires_user_confirmation=True,
                )
            )
        else:
            drafts.append(
                _DraftRecommendation(
                    category="preferred_skills",
                    priority="low",
                    title=f"Consider highlighting preferred skill: {missing.name}",
                    explanation=(
                        f"The job description mentions {missing.name} as a preferred "
                        f"{missing.skill_type} qualification. It is not mandatory, "
                        "but relevant evidence can strengthen alignment."
                    ),
                    suggested_action=(
                        f"If you have genuine experience with {missing.name}, include it "
                        "in your Skills or Projects section; otherwise you can safely omit it."
                    ),
                    evidence_source=f"JD preferred {missing.skill_type} skill: {missing.name}",
                    requires_user_confirmation=True,
                )
            )


def _add_structure_recommendations(
    drafts: list[_DraftRecommendation],
    resume_analysis: ResumeAnalysisData,
) -> None:
    """Recommend missing core structural resume sections without penalizing optional ones."""
    detected_names = {sec.section_name for sec in resume_analysis.detected_sections}

    for group_label, candidate_sections, priority in _REQUIRED_STRUCTURE_GROUPS:
        if any(name in detected_names for name in candidate_sections):
            continue

        drafts.append(
            _DraftRecommendation(
                category="resume_structure",
                priority=priority,
                title=f"Add core resume section: {group_label}",
                explanation=(
                    f"No {group_label.lower()} section was detected in your resume. "
                    "Automated screening expects core sections for clear categorization."
                ),
                suggested_action=(
                    f"Include a clearly titled {group_label} heading containing your "
                    "authentic background details."
                ),
                evidence_source=f"Resume section detection (missing core group: {group_label})",
                requires_user_confirmation=True,
            )
        )


def _add_qualification_recommendations(
    drafts: list[_DraftRecommendation],
    matching_result: ResumeMatchData,
) -> None:
    """Clarify unverified qualification requirements without inventing credentials."""
    for comparison in matching_result.qualification_comparisons:
        if comparison.status != "not_verified":
            continue

        priority: RecommendationPriority = "low" if comparison.is_preferred else "medium"

        if comparison.qualification_type == "education":
            action = (
                "If you hold a matching degree, state the full degree level and field "
                "of study clearly under your Education section."
            )
        elif comparison.qualification_type == "certification":
            action = (
                "If you hold this certification, list its full official title under a "
                "Certifications section."
            )
        else:
            action = (
                "If you meet this experience requirement, clarify role date ranges "
                "(e.g., YYYY - YYYY) and specify the relevant technologies used in each role."
            )

        drafts.append(
            _DraftRecommendation(
                category="qualification_evidence",
                priority=priority,
                title=f"Clarify unverified {comparison.qualification_type} requirement",
                explanation=(
                    f"Requirement '{comparison.requirement_text}' was marked not_verified "
                    f"({comparison.reason}) This indicates insufficient explicit evidence, "
                    "not necessarily that you lack the qualification."
                ),
                suggested_action=action,
                evidence_source=(
                    f"JD {comparison.qualification_type} requirement: {comparison.requirement_text}"
                ),
                requires_user_confirmation=True,
            )
        )


def _add_contact_and_readability_recommendations(
    drafts: list[_DraftRecommendation],
    resume_analysis: ResumeAnalysisData,
    extracted_text: str | None,
) -> None:
    """Identify missing email/phone signals or limited extractable text readability."""
    searchable_text = extracted_text or "\n".join(
        sec.content for sec in resume_analysis.detected_sections
    )

    if not _EMAIL_RE.search(searchable_text):
        drafts.append(
            _DraftRecommendation(
                category="contact_and_readability",
                priority="high",
                title="Add an identifiable email address",
                explanation=(
                    "No valid email pattern was detected in the extracted resume text, "
                    "which prevents recruiters or screening systems from identifying contact details."
                ),
                suggested_action=(
                    "Place a standard contact email address in plain text near the top of your resume."
                ),
                evidence_source="Resume extracted text contact check (email signal absent)",
                requires_user_confirmation=True,
            )
        )

    if not _PHONE_RE.search(searchable_text):
        drafts.append(
            _DraftRecommendation(
                category="contact_and_readability",
                priority="medium",
                title="Add a reachable phone number",
                explanation=(
                    "No phone number pattern was detected in the extracted resume text."
                ),
                suggested_action=(
                    "Include a formatted phone number in your resume header if you wish to be reached by phone."
                ),
                evidence_source="Resume extracted text contact check (phone signal absent)",
                requires_user_confirmation=True,
            )
        )

    metrics = resume_analysis.document_metrics
    if metrics.character_count < 200 or metrics.total_detected_sections == 0:
        drafts.append(
            _DraftRecommendation(
                category="contact_and_readability",
                priority="high",
                title="Improve extractable text and section headings",
                explanation=(
                    f"Extracted text is minimal ({metrics.character_count} characters across "
                    f"{metrics.total_detected_sections} recognized section(s)), which limits "
                    "automated text parsing."
                ),
                suggested_action=(
                    "Ensure your PDF contains selectable text (not scanned images) and "
                    "uses standard plain-text headings for key sections."
                ),
                evidence_source=(
                    f"Document metrics (character_count={metrics.character_count}, "
                    f"detected_sections={metrics.total_detected_sections})"
                ),
                requires_user_confirmation=False,
            )
        )

    if metrics.page_count == 0 or metrics.page_count > 4:
        drafts.append(
            _DraftRecommendation(
                category="contact_and_readability",
                priority="low",
                title="Review resume page length",
                explanation=(
                    f"The uploaded resume has {metrics.page_count} page(s), outside the "
                    "typical 1 to 4 page readability range."
                ),
                suggested_action=(
                    "Consider tightening older or redundant entries so the resume remains "
                    "concise and focused on relevant experience."
                ),
                evidence_source=f"Document metrics (page_count={metrics.page_count})",
                requires_user_confirmation=True,
            )
        )


def _add_content_clarity_recommendations(
    drafts: list[_DraftRecommendation],
    resume_analysis: ResumeAnalysisData,
) -> None:
    """Detect weak/vague bullet patterns without inventing metrics or achievements."""
    all_bullets: list[tuple[str, str]] = []

    for section in resume_analysis.detected_sections:
        if section.section_name not in _BULLET_SECTIONS:
            continue
        for line in section.content.splitlines():
            match = _BULLET_LINE_RE.match(line.strip())
            if match:
                bullet_body = match.group(1).strip()
                if bullet_body:
                    all_bullets.append((section.section_name, bullet_body))

    if not all_bullets:
        return

    seen_weak_bullets: set[str] = set()
    has_any_metric = False

    for section_name, bullet_text in all_bullets:
        if _METRIC_SIGNAL_RE.search(bullet_text):
            has_any_metric = True

        if bullet_text in seen_weak_bullets:
            continue

        if _WEAK_BULLET_PREFIX_RE.match(bullet_text):
            seen_weak_bullets.add(bullet_text)
            drafts.append(
                _DraftRecommendation(
                    category="content_clarity",
                    priority="medium",
                    title="Strengthen passive bullet phrasing",
                    explanation=(
                        f"The bullet '{bullet_text}' begins with passive phrasing "
                        "rather than a direct action verb."
                    ),
                    suggested_action=(
                        "Rewrite using an active verb that accurately describes what you "
                        "built, implemented, or maintained (for example, 'Implemented...' or "
                        "'Maintained...'), without adding unperformed tasks or technologies."
                    ),
                    evidence_source=f"{section_name}: '{bullet_text}'",
                    requires_user_confirmation=True,
                )
            )
        elif len(bullet_text.split()) <= 4 or len(bullet_text) < 25:
            seen_weak_bullets.add(bullet_text)
            drafts.append(
                _DraftRecommendation(
                    category="content_clarity",
                    priority="low",
                    title="Add context to brief bullet point",
                    explanation=(
                        f"The bullet '{bullet_text}' is very brief and may omit useful "
                        "context about scope or tools used."
                    ),
                    suggested_action=(
                        "Consider expanding this bullet with the genuine tools you used "
                        "and the concrete outcome (using placeholders like '[outcome]' "
                        "only where you have real details)."
                    ),
                    evidence_source=f"{section_name}: '{bullet_text}'",
                    requires_user_confirmation=True,
                )
            )

    if not has_any_metric:
        drafts.append(
            _DraftRecommendation(
                category="content_clarity",
                priority="low",
                title="Include measurable outcomes where available",
                explanation=(
                    "No quantifiable metrics were detected across your experience or project "
                    "bullet points."
                ),
                suggested_action=(
                    "Where genuine data exists, add real measurable outcomes (such as "
                    "'[reduced latency by X%]' or '[supported N users]'). Do not estimate "
                    "or fabricate figures."
                ),
                evidence_source="work_experience / projects bullet points (no numeric outcomes detected)",
                requires_user_confirmation=True,
            )
        )


def generate_recommendations(
    resume_analysis: ResumeAnalysisData,
    job_description_analysis: JobDescriptionAnalysisData,
    matching_result: ResumeMatchData,
    ats_score_result: ATSScoreData,
    extracted_text: str | None = None,
) -> RecommendationsData:
    """Generate deterministic, evidence-based resume recommendations without AI."""
    # Reference JD and ATS inputs explicitly for context consistency and future extensibility.
    _ = (job_description_analysis.character_count, ats_score_result.overall_score)

    drafts: list[_DraftRecommendation] = []
    _add_skill_recommendations(drafts, matching_result)
    _add_structure_recommendations(drafts, resume_analysis)
    _add_qualification_recommendations(drafts, matching_result)
    _add_contact_and_readability_recommendations(drafts, resume_analysis, extracted_text)
    _add_content_clarity_recommendations(drafts, resume_analysis)

    drafts.sort(key=lambda item: _PRIORITY_ORDER[item.priority])

    items: list[RecommendationItem] = [
        RecommendationItem(
            recommendation_id=f"rec-{index:03d}",
            category=draft.category,
            priority=draft.priority,
            title=draft.title,
            explanation=draft.explanation,
            suggested_action=draft.suggested_action,
            evidence_source=draft.evidence_source,
            requires_user_confirmation=draft.requires_user_confirmation,
        )
        for index, draft in enumerate(drafts, start=1)
    ]

    counts = PriorityCounts(
        high=sum(1 for item in items if item.priority == "high"),
        medium=sum(1 for item in items if item.priority == "medium"),
        low=sum(1 for item in items if item.priority == "low"),
    )

    return RecommendationsData(
        resume_id=resume_analysis.resume_id,
        filename=resume_analysis.filename,
        recommendations=items,
        total_recommendations=len(items),
        priority_counts=counts,
    )
