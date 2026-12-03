"""Deterministic, explainable ATS-style scoring engine."""

import re
from dataclasses import dataclass

from app.ats.schemas import ATSComponentScore, ATSScoreData, ScoreLabel
from app.job_description.schemas import JobDescriptionAnalysisData
from app.matching.schemas import ResumeMatchData
from app.resume.schemas import ResumeAnalysisData

BASE_WEIGHTS: dict[str, float] = {
    "required_technical_skills": 40.0,
    "preferred_technical_skills": 10.0,
    "required_soft_skills": 10.0,
    "preferred_soft_skills": 5.0,
    "education_and_qualifications": 15.0,
    "resume_structure_and_completeness": 10.0,
    "contact_information_and_readability": 10.0,
}

SCORE_THRESHOLDS: dict[str, str] = {
    "Excellent": "85.0 - 100.0",
    "Good": "70.0 - 84.99",
    "Fair": "50.0 - 69.99",
    "Needs Improvement": "0.0 - 49.99",
}

# Core structural groups expected on standard resumes; optional sections do not penalize.
_REQUIRED_STRUCTURE_GROUPS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Summary or Career Objective", ("professional_summary", "career_objective")),
    ("Skills", ("technical_skills", "soft_skills")),
    ("Experience or Projects", ("work_experience", "internships", "projects")),
    ("Education", ("education",)),
)

_OPTIONAL_SECTIONS: tuple[str, ...] = (
    "personal_information",
    "certifications",
    "achievements",
    "publications",
    "languages",
    "interests",
)

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"(?:\+?\d[\d\s().-]{7,}\d)")

_ATS_DISCLAIMER = (
    "This score is a transparent, project-specific deterministic evaluation based on "
    "explicit text extraction and rule-based matching. It does not replicate any "
    "proprietary commercial ATS algorithm and does not guarantee interview or hiring outcomes."
)


@dataclass
class _RawComponent:
    component: str
    label: str
    base_weight: float
    raw_percentage: float | None
    applicable: bool
    explanation: str


def _determine_score_label(score: float) -> ScoreLabel:
    if score >= 85.0:
        return "Excellent"
    if score >= 70.0:
        return "Good"
    if score >= 50.0:
        return "Fair"
    return "Needs Improvement"


def _evaluate_skill_component(
    component: str,
    label: str,
    matched: int,
    total: int,
) -> _RawComponent:
    base_weight = BASE_WEIGHTS[component]
    if total == 0:
        return _RawComponent(
            component=component,
            label=label,
            base_weight=base_weight,
            raw_percentage=None,
            applicable=False,
            explanation=(
                f"No {label.lower()} were stated in the job description; "
                "base weight redistributed across applicable categories."
            ),
        )

    pct = round((matched / total) * 100.0, 2)
    return _RawComponent(
        component=component,
        label=label,
        base_weight=base_weight,
        raw_percentage=pct,
        applicable=True,
        explanation=f"Matched {matched} of {total} {label.lower()} ({pct}%).",
    )


def _evaluate_qualifications(matching_result: ResumeMatchData) -> _RawComponent:
    comparisons = matching_result.qualification_comparisons
    base_weight = BASE_WEIGHTS["education_and_qualifications"]
    total = len(comparisons)

    if total == 0:
        return _RawComponent(
            component="education_and_qualifications",
            label="Education and Qualifications",
            base_weight=base_weight,
            raw_percentage=None,
            applicable=False,
            explanation=(
                "No explicit education, certification, or years-of-experience "
                "requirements were found in the job description; base weight redistributed."
            ),
        )

    matched_count = sum(1 for q in comparisons if q.status == "matched")
    unverified_count = sum(1 for q in comparisons if q.status == "not_verified")
    pct = round((matched_count / total) * 100.0, 2)
    return _RawComponent(
        component="education_and_qualifications",
        label="Education and Qualifications",
        base_weight=base_weight,
        raw_percentage=pct,
        applicable=True,
        explanation=(
            f"Explicitly verified {matched_count} of {total} qualification requirements "
            f"({unverified_count} marked not_verified and given 0 automatic credit due "
            "to insufficient explicit evidence)."
        ),
    )


def _evaluate_structure(
    resume_analysis: ResumeAnalysisData,
) -> tuple[_RawComponent, list[str]]:
    detected_names = {s.section_name for s in resume_analysis.detected_sections}
    present_groups: list[str] = []
    missing_groups: list[str] = []

    for group_label, candidates in _REQUIRED_STRUCTURE_GROUPS:
        if any(name in detected_names for name in candidates):
            present_groups.append(group_label)
        else:
            missing_groups.append(group_label)

    total_groups = len(_REQUIRED_STRUCTURE_GROUPS)
    pct = round((len(present_groups) / total_groups) * 100.0, 2)

    explanation = (
        f"Present {len(present_groups)} of {total_groups} core section groups "
        f"({', '.join(present_groups) if present_groups else 'none'}). "
        f"Optional sections ({', '.join(_OPTIONAL_SECTIONS)}) are never penalized if absent."
    )
    if missing_groups:
        explanation += f" Missing core groups: {', '.join(missing_groups)}."

    return (
        _RawComponent(
            component="resume_structure_and_completeness",
            label="Resume Structure and Completeness",
            base_weight=BASE_WEIGHTS["resume_structure_and_completeness"],
            raw_percentage=pct,
            applicable=True,
            explanation=explanation,
        ),
        missing_groups,
    )


def _evaluate_contact_and_readability(
    resume_analysis: ResumeAnalysisData,
    extracted_text: str | None = None,
) -> tuple[_RawComponent, bool, bool, bool, bool]:
    searchable_text = extracted_text or "\n".join(
        section.content for section in resume_analysis.detected_sections
    )

    has_email = bool(_EMAIL_RE.search(searchable_text))
    has_phone = bool(_PHONE_RE.search(searchable_text))
    metrics = resume_analysis.document_metrics
    has_readable_text = metrics.character_count >= 200 and metrics.total_detected_sections >= 1
    has_reasonable_pages = 1 <= metrics.page_count <= 4

    checks = (has_email, has_phone, has_readable_text, has_reasonable_pages)
    passed = sum(1 for passed_check in checks if passed_check)
    pct = round((passed / len(checks)) * 100.0, 2)

    check_details = [
        f"email={'detected' if has_email else 'missing'}",
        f"phone={'detected' if has_phone else 'missing'}",
        f"text_readability={'adequate' if has_readable_text else 'limited'}",
        f"page_count={metrics.page_count} ({'within 1-4 pages' if has_reasonable_pages else 'outside 1-4 pages'})",
    ]
    explanation = (
        f"Passed {passed} of 4 deterministic text/contact checks "
        f"({'; '.join(check_details)}). No visual PDF layout inspection is claimed."
    )

    return (
        _RawComponent(
            component="contact_information_and_readability",
            label="Contact Information and Readability",
            base_weight=BASE_WEIGHTS["contact_information_and_readability"],
            raw_percentage=pct,
            applicable=True,
            explanation=explanation,
        ),
        has_email,
        has_phone,
        has_readable_text,
        has_reasonable_pages,
    )


def calculate_ats_score(
    resume_analysis: ResumeAnalysisData,
    job_description_analysis: JobDescriptionAnalysisData,
    matching_result: ResumeMatchData,
    extracted_text: str | None = None,
) -> ATSScoreData:
    """Calculate a transparent, deterministic ATS-style score from matching evidence."""
    metrics = matching_result.metrics

    raw_req_tech = _evaluate_skill_component(
        "required_technical_skills",
        "Required Technical Skills",
        metrics.matched_required_technical_skills,
        metrics.total_required_technical_skills,
    )
    raw_pref_tech = _evaluate_skill_component(
        "preferred_technical_skills",
        "Preferred Technical Skills",
        metrics.matched_preferred_technical_skills,
        metrics.total_preferred_technical_skills,
    )
    raw_req_soft = _evaluate_skill_component(
        "required_soft_skills",
        "Required Soft Skills",
        metrics.matched_required_soft_skills,
        metrics.total_required_soft_skills,
    )
    raw_pref_soft = _evaluate_skill_component(
        "preferred_soft_skills",
        "Preferred Soft Skills",
        metrics.matched_preferred_soft_skills,
        metrics.total_preferred_soft_skills,
    )
    raw_quals = _evaluate_qualifications(matching_result)
    raw_structure, missing_core_groups = _evaluate_structure(resume_analysis)
    (
        raw_contact,
        has_email,
        has_phone,
        has_readable_text,
        has_reasonable_pages,
    ) = _evaluate_contact_and_readability(resume_analysis, extracted_text=extracted_text)

    raw_components = [
        raw_req_tech,
        raw_pref_tech,
        raw_req_soft,
        raw_pref_soft,
        raw_quals,
        raw_structure,
        raw_contact,
    ]

    applicable_base_sum = sum(c.base_weight for c in raw_components if c.applicable)
    redistributed = applicable_base_sum < 100.0

    scored_components: list[ATSComponentScore] = []
    exact_total = 0.0

    for item in raw_components:
        if not item.applicable or item.raw_percentage is None:
            scored_components.append(
                ATSComponentScore(
                    component=item.component,
                    label=item.label,
                    base_weight=item.base_weight,
                    effective_weight=0.0,
                    raw_percentage=None,
                    weighted_score=0.0,
                    applicable=False,
                    explanation=item.explanation,
                )
            )
            continue

        exact_effective = (item.base_weight / applicable_base_sum) * 100.0
        exact_contribution = (item.raw_percentage / 100.0) * exact_effective
        exact_total += exact_contribution

        scored_components.append(
            ATSComponentScore(
                component=item.component,
                label=item.label,
                base_weight=item.base_weight,
                effective_weight=round(exact_effective, 2),
                raw_percentage=item.raw_percentage,
                weighted_score=round(exact_contribution, 2),
                applicable=True,
                explanation=item.explanation,
            )
        )

    overall_score = round(max(0.0, min(100.0, exact_total)), 2)
    score_label = _determine_score_label(overall_score)

    matched_requirements = [
        f"{m.name} ({m.requirement_level} {m.skill_type} skill)"
        for m in matching_result.matched_skills
    ] + [
        f"{q.qualification_type}: {q.requirement_text}"
        for q in matching_result.qualification_comparisons
        if q.status == "matched"
    ]

    missing_requirements = [
        f"{m.name} ({m.requirement_level} {m.skill_type} skill)"
        for m in matching_result.missing_skills
    ]

    unverified_requirements = [
        f"{q.qualification_type}: {q.requirement_text}"
        for q in matching_result.qualification_comparisons
        if q.status == "not_verified"
    ]

    strengths: list[str] = []
    if metrics.total_required_technical_skills > 0 and (
        metrics.matched_required_technical_skills == metrics.total_required_technical_skills
    ):
        strengths.append("Matched all required technical skills listed in the job description.")
    elif metrics.matched_required_technical_skills > 0:
        strengths.append(
            f"Matched {metrics.matched_required_technical_skills} of "
            f"{metrics.total_required_technical_skills} required technical skills."
        )

    if metrics.matched_required_soft_skills > 0:
        strengths.append(
            f"Demonstrated {metrics.matched_required_soft_skills} of "
            f"{metrics.total_required_soft_skills} required soft skills."
        )

    if not missing_core_groups:
        strengths.append("Includes all core resume structural sections (summary/objective, skills, experience/projects, education).")

    if has_email and has_phone:
        strengths.append("Contains both identifiable email and phone contact signals.")

    verified_quals = [
        q for q in matching_result.qualification_comparisons if q.status == "matched"
    ]
    if verified_quals:
        strengths.append(
            f"Explicitly verified {len(verified_quals)} qualification requirement(s) from resume sections."
        )

    recommendations: list[str] = []
    missing_required_skills = [
        m.name for m in matching_result.missing_skills if m.requirement_level == "required"
    ]
    missing_preferred_skills = [
        m.name for m in matching_result.missing_skills if m.requirement_level == "preferred"
    ]
    if missing_required_skills:
        recommendations.append(
            "If you have genuine experience with these required skills, add them explicitly to your skills or experience sections: "
            + ", ".join(missing_required_skills)
            + "."
        )
    if missing_preferred_skills:
        recommendations.append(
            "Consider highlighting relevant experience with preferred skills if applicable: "
            + ", ".join(missing_preferred_skills)
            + "."
        )
    if unverified_requirements:
        recommendations.append(
            "Clarify unverified qualification details (such as explicit degree field, certifications, or role dates/years) where applicable so they can be verified directly."
        )
    if missing_core_groups:
        recommendations.append(
            "Add missing core resume section(s): " + ", ".join(missing_core_groups) + "."
        )
    if not has_email or not has_phone:
        missing_contacts = [
            item
            for item, present in (("email address", has_email), ("phone number", has_phone))
            if not present
        ]
        recommendations.append(
            "Include clear contact details (" + " and ".join(missing_contacts) + ") in your resume header."
        )
    if not has_readable_text:
        recommendations.append(
            "Expand extractable text content and clear section headings so automated parsers can read your background."
        )
    if not has_reasonable_pages:
        recommendations.append(
            "Aim for a concise 1 to 4 page resume length for standard screening readability."
        )

    redistribution_note = (
        "Categories with zero JD requirements were excluded (not awarded automatic full credit) "
        f"and their weights were redistributed proportionally across the {applicable_base_sum:.0f} "
        "applicable base-weight points to normalize to 100."
        if redistributed
        else "All 7 categories applied with their exact base weights totaling 100."
    )
    unverified_note = (
        f" {len(unverified_requirements)} qualification requirement(s) marked not_verified "
        "received no automatic credit rather than assuming satisfaction or absence."
        if unverified_requirements
        else ""
    )
    jd_context_note = (
        f" Evaluated against {len(job_description_analysis.detected_sections)} detected JD section(s)."
        if job_description_analysis.detected_sections
        else ""
    )
    score_explanation = (
        f"Overall ATS-style score is {overall_score}/100 ({score_label}). "
        f"{redistribution_note}{unverified_note}{jd_context_note}"
    )

    return ATSScoreData(
        resume_id=resume_analysis.resume_id,
        filename=resume_analysis.filename,
        overall_score=overall_score,
        score_label=score_label,
        score_thresholds=dict(SCORE_THRESHOLDS),
        components=scored_components,
        matched_requirements=matched_requirements,
        missing_requirements=missing_requirements,
        unverified_requirements=unverified_requirements,
        strengths=strengths,
        improvement_recommendations=recommendations,
        score_explanation=score_explanation,
        disclaimer=_ATS_DISCLAIMER,
    )
