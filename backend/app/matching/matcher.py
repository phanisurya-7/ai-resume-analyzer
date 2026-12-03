"""Deterministic resume-to-job-description matching engine."""

import re
from datetime import datetime

from app.job_description.schemas import (
    ExperienceRequirement,
    JobDescriptionAnalysisData,
    JobDescriptionSkill,
)
from app.matching.schemas import (
    MatchedSkill,
    MatchingMetrics,
    MissingSkill,
    QualificationComparison,
    RequirementLevel,
    ResumeMatchData,
    SkillType,
)
from app.resume.schemas import DetectedSection, ExtractedSkill, ResumeAnalysisData
from app.resume.skill_extractor import match_skills_in_text

_DEGREE_PATTERNS: tuple[tuple[int, re.Pattern[str]], ...] = (
    (4, re.compile(r"\b(?:ph\.?d\.?|doctorate)\b", re.IGNORECASE)),
    (
        3,
        re.compile(
            r"(?:\b(?:master(?:'s)?|m\.s\.?|m\.?tech|mba)\b|(?-i:\bMS\b))",
            re.IGNORECASE,
        ),
    ),
    (
        2,
        re.compile(
            r"(?:\b(?:bachelor(?:'s)?|b\.s\.?|b\.a\.?|b\.?tech|b\.e\.?)\b|(?-i:\b(?:BS|BA)\b))",
            re.IGNORECASE,
        ),
    ),
    (1, re.compile(r"\bassociate(?:'s)?\s+degree\b", re.IGNORECASE)),
)

_FIELD_AFTER_IN_RE = re.compile(
    r"\b(?:degree|bachelor(?:'s)?|master(?:'s)?|ph\.?d\.?|doctorate|b\.s\.?|m\.s\.?|bs|ms)\s+in\s+"
    r"([a-zA-Z][a-zA-Z\s&/-]{1,50}?)(?:\s+or\b|\s+required\b|\s+preferred\b|,|\.|$)",
    re.IGNORECASE,
)

_CERT_STOPWORDS = frozenset(
    {
        "certified",
        "certification",
        "certifications",
        "certificate",
        "certificates",
        "professional",
        "associate",
        "foundational",
        "specialty",
        "required",
        "preferred",
        "optional",
        "or",
        "and",
        "in",
        "of",
        "the",
        "a",
        "an",
        "is",
        "plus",
        "equivalent",
        "valid",
        "active",
    }
)

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_EXPLICIT_YEARS_RE = re.compile(
    r"\b(\d{1,2})\s*\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:experience|working)?",
    re.IGNORECASE,
)
_YEAR_RANGE_RE = re.compile(
    r"\b(19\d{2}|20\d{2})\s*(?:-|–|—|to)\s*(19\d{2}|20\d{2}|present|current)\b",
    re.IGNORECASE,
)


def _compute_percentage(matched: int, total: int) -> float | None:
    """Compute percentage rounded to 2 decimals, returning None when total is zero."""
    if total == 0:
        return None
    return round((matched / total) * 100.0, 2)


def _compare_skill_group(
    jd_skills: list[JobDescriptionSkill],
    resume_skill_map: dict[str, ExtractedSkill],
    requirement_level: RequirementLevel,
    skill_type: SkillType,
) -> tuple[list[MatchedSkill], list[MissingSkill], int]:
    """Compare one JD skill bucket against canonical extracted resume skills."""
    matched: list[MatchedSkill] = []
    missing: list[MissingSkill] = []

    for jd_skill in jd_skills:
        resume_match = resume_skill_map.get(jd_skill.name.lower())
        if resume_match is not None:
            matched.append(
                MatchedSkill(
                    name=jd_skill.name,
                    category=jd_skill.category,
                    requirement_level=requirement_level,
                    skill_type=skill_type,
                    resume_evidence_sections=list(resume_match.source_sections),
                )
            )
        else:
            missing.append(
                MissingSkill(
                    name=jd_skill.name,
                    category=jd_skill.category,
                    requirement_level=requirement_level,
                    skill_type=skill_type,
                )
            )

    return matched, missing, len(matched)


def _get_section_map(sections: list[DetectedSection]) -> dict[str, list[DetectedSection]]:
    grouped: dict[str, list[DetectedSection]] = {}
    for section in sections:
        grouped.setdefault(section.section_name, []).append(section)
    return grouped


def _extract_degree_rank(text: str) -> int:
    for rank, pattern in _DEGREE_PATTERNS:
        if pattern.search(text):
            return rank
    return 0


def _compare_education(
    requirements: list[str],
    section_map: dict[str, list[DetectedSection]],
) -> list[QualificationComparison]:
    """Verify education requirements conservatively against resume education sections."""
    if not requirements:
        return []

    edu_sections = section_map.get("education", [])
    edu_lines = [
        line.strip()
        for sec in edu_sections
        for line in sec.content.splitlines()
        if line.strip()
    ]

    comparisons: list[QualificationComparison] = []
    for req_text in requirements:
        is_pref = "preferred" in req_text.lower() or "nice to have" in req_text.lower()
        if not edu_lines:
            comparisons.append(
                QualificationComparison(
                    qualification_type="education",
                    requirement_text=req_text,
                    status="not_verified",
                    is_preferred=is_pref,
                    reason="No explicit education section found in resume.",
                )
            )
            continue

        jd_rank = _extract_degree_rank(req_text)
        if jd_rank == 0:
            comparisons.append(
                QualificationComparison(
                    qualification_type="education",
                    requirement_text=req_text,
                    status="not_verified",
                    is_preferred=is_pref,
                    reason="Insufficient degree-level specificity to verify automatically.",
                )
            )
            continue

        field_match = _FIELD_AFTER_IN_RE.search(req_text)
        required_field_tokens = (
            [t for t in _TOKEN_RE.findall(field_match.group(1).lower()) if len(t) > 1]
            if field_match
            else []
        )

        matched_line: str | None = None
        for line in edu_lines:
            resume_rank = _extract_degree_rank(line)
            if resume_rank < jd_rank:
                continue
            if required_field_tokens:
                line_tokens = set(_TOKEN_RE.findall(line.lower()))
                if not all(token in line_tokens for token in required_field_tokens):
                    continue
            matched_line = line
            break

        if matched_line is not None:
            comparisons.append(
                QualificationComparison(
                    qualification_type="education",
                    requirement_text=req_text,
                    status="matched",
                    is_preferred=is_pref,
                    evidence_section="education",
                    evidence_excerpt=matched_line,
                    reason="Resume education section explicitly satisfies degree criteria.",
                )
            )
        else:
            comparisons.append(
                QualificationComparison(
                    qualification_type="education",
                    requirement_text=req_text,
                    status="not_verified",
                    is_preferred=is_pref,
                    reason="Resume education section does not explicitly verify the required degree or field.",
                )
            )

    return comparisons


def _compare_certifications(
    requirements: list[str],
    section_map: dict[str, list[DetectedSection]],
) -> list[QualificationComparison]:
    """Verify certification requirements conservatively against resume certifications."""
    if not requirements:
        return []

    cert_sections = section_map.get("certifications", [])
    cert_lines = [
        line.strip()
        for sec in cert_sections
        for line in sec.content.splitlines()
        if line.strip()
    ]

    comparisons: list[QualificationComparison] = []
    for req_text in requirements:
        is_pref = "preferred" in req_text.lower() or "nice to have" in req_text.lower()
        if not cert_lines:
            comparisons.append(
                QualificationComparison(
                    qualification_type="certification",
                    requirement_text=req_text,
                    status="not_verified",
                    is_preferred=is_pref,
                    reason="No certifications section found in resume.",
                )
            )
            continue

        distinctive_tokens = [
            tok
            for tok in _TOKEN_RE.findall(req_text.lower())
            if tok not in _CERT_STOPWORDS and len(tok) >= 2
        ]
        if not distinctive_tokens:
            comparisons.append(
                QualificationComparison(
                    qualification_type="certification",
                    requirement_text=req_text,
                    status="not_verified",
                    is_preferred=is_pref,
                    reason="Certification requirement lacks specific identifiers to verify.",
                )
            )
            continue

        matched_line: str | None = None
        for line in cert_lines:
            line_tokens = set(_TOKEN_RE.findall(line.lower()))
            if all(tok in line_tokens for tok in distinctive_tokens):
                matched_line = line
                break

        if matched_line is not None:
            comparisons.append(
                QualificationComparison(
                    qualification_type="certification",
                    requirement_text=req_text,
                    status="matched",
                    is_preferred=is_pref,
                    evidence_section="certifications",
                    evidence_excerpt=matched_line,
                    reason="Matching certification found in resume certifications section.",
                )
            )
        else:
            comparisons.append(
                QualificationComparison(
                    qualification_type="certification",
                    requirement_text=req_text,
                    status="not_verified",
                    is_preferred=is_pref,
                    reason="Matching certification could not be verified in resume certifications.",
                )
            )

    return comparisons


def _calculate_non_overlapping_years(text: str) -> int | None:
    """Compute conservative whole-year span from explicit YYYY - YYYY/Present ranges."""
    intervals: list[tuple[int, int]] = []
    current_year = datetime.now().year

    for start_str, end_str in _YEAR_RANGE_RE.findall(text):
        start_year = int(start_str)
        end_year = current_year if end_str.lower() in {"present", "current"} else int(end_str)
        if start_year <= end_year:
            intervals.append((start_year, end_year))

    if not intervals:
        return None

    intervals.sort()
    merged: list[list[int]] = [[intervals[0][0], intervals[0][1]]]
    for start, end in intervals[1:]:
        if start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])

    return sum(end - start for start, end in merged)


def _compare_experience(
    requirements: list[ExperienceRequirement],
    section_map: dict[str, list[DetectedSection]],
) -> list[QualificationComparison]:
    """Verify experience requirements conservatively; mark ambiguous cases as not_verified."""
    if not requirements:
        return []

    exp_sections = section_map.get("work_experience", [])
    summary_sections = section_map.get("professional_summary", [])
    exp_text = "\n".join(sec.content for sec in exp_sections)
    combined_exp_and_summary = "\n".join(sec.content for sec in [*exp_sections, *summary_sections])

    comparisons: list[QualificationComparison] = []
    for req in requirements:
        if not exp_sections and not summary_sections:
            comparisons.append(
                QualificationComparison(
                    qualification_type="experience",
                    requirement_text=req.requirement_text,
                    status="not_verified",
                    is_preferred=req.is_preferred,
                    reason="No work experience section found in resume.",
                )
            )
            continue

        if req.minimum_years is None:
            comparisons.append(
                QualificationComparison(
                    qualification_type="experience",
                    requirement_text=req.requirement_text,
                    status="not_verified",
                    is_preferred=req.is_preferred,
                    reason="Requirement does not specify quantifiable years for automated verification.",
                )
            )
            continue

        # If the JD experience line names specific technical skills, require those in experience.
        req_tech_skills, _ = match_skills_in_text(req.requirement_text)
        exp_tech_skills, _ = match_skills_in_text(combined_exp_and_summary)
        exp_skill_names = {s.name for s in exp_tech_skills}
        missing_named_skills = [s.name for s in req_tech_skills if s.name not in exp_skill_names]
        if missing_named_skills:
            comparisons.append(
                QualificationComparison(
                    qualification_type="experience",
                    requirement_text=req.requirement_text,
                    status="not_verified",
                    is_preferred=req.is_preferred,
                    reason=(
                        "Resume experience does not explicitly verify the specified "
                        f"skill(s): {', '.join(missing_named_skills)}."
                    ),
                )
            )
            continue

        # Check explicit "N+ years" claim first, then conservative year-range span in work_experience.
        explicit_match: tuple[str, str] | None = None
        for sec in [*exp_sections, *summary_sections]:
            for line in sec.content.splitlines():
                for years_str in _EXPLICIT_YEARS_RE.findall(line):
                    if int(years_str) >= req.minimum_years:
                        explicit_match = (sec.section_name, line.strip())
                        break
                if explicit_match is not None:
                    break
            if explicit_match is not None:
                break

        if explicit_match is not None:
            comparisons.append(
                QualificationComparison(
                    qualification_type="experience",
                    requirement_text=req.requirement_text,
                    status="matched",
                    is_preferred=req.is_preferred,
                    evidence_section=explicit_match[0],
                    evidence_excerpt=explicit_match[1],
                    reason="Resume explicitly states sufficient years of experience.",
                )
            )
            continue

        span_years = _calculate_non_overlapping_years(exp_text) if exp_text else None
        date_range_count = len(_YEAR_RANGE_RE.findall(exp_text)) if exp_text else 0
        can_verify_span = not req_tech_skills or date_range_count == 1
        if can_verify_span and span_years is not None and span_years >= req.minimum_years:
            comparisons.append(
                QualificationComparison(
                    qualification_type="experience",
                    requirement_text=req.requirement_text,
                    status="matched",
                    is_preferred=req.is_preferred,
                    evidence_section="work_experience",
                    evidence_excerpt=f"Non-overlapping date span of {span_years} year(s) in work_experience",
                    reason="Work experience date ranges span at least the required minimum years.",
                )
            )
            continue

        comparisons.append(
            QualificationComparison(
                qualification_type="experience",
                requirement_text=req.requirement_text,
                status="not_verified",
                is_preferred=req.is_preferred,
                reason="Insufficient explicit duration evidence in resume to confirm required years.",
            )
        )

    return comparisons


def match_resume_to_job(
    resume_analysis: ResumeAnalysisData,
    job_description_analysis: JobDescriptionAnalysisData,
) -> ResumeMatchData:
    """Compare structured resume analysis against parsed job description requirements."""
    resume_tech_map = {s.name.lower(): s for s in resume_analysis.technical_skills}
    resume_soft_map = {s.name.lower(): s for s in resume_analysis.soft_skills}

    matched_skills: list[MatchedSkill] = []
    missing_skills: list[MissingSkill] = []

    req_tech_matched, req_tech_missing, matched_req_tech_count = _compare_skill_group(
        job_description_analysis.required_technical_skills,
        resume_tech_map,
        requirement_level="required",
        skill_type="technical",
    )
    pref_tech_matched, pref_tech_missing, matched_pref_tech_count = _compare_skill_group(
        job_description_analysis.preferred_technical_skills,
        resume_tech_map,
        requirement_level="preferred",
        skill_type="technical",
    )
    req_soft_matched, req_soft_missing, matched_req_soft_count = _compare_skill_group(
        job_description_analysis.required_soft_skills,
        resume_soft_map,
        requirement_level="required",
        skill_type="soft",
    )
    pref_soft_matched, pref_soft_missing, matched_pref_soft_count = _compare_skill_group(
        job_description_analysis.preferred_soft_skills,
        resume_soft_map,
        requirement_level="preferred",
        skill_type="soft",
    )

    matched_skills.extend(req_tech_matched)
    matched_skills.extend(pref_tech_matched)
    matched_skills.extend(req_soft_matched)
    matched_skills.extend(pref_soft_matched)

    missing_skills.extend(req_tech_missing)
    missing_skills.extend(pref_tech_missing)
    missing_skills.extend(req_soft_missing)
    missing_skills.extend(pref_soft_missing)

    total_req_tech = len(job_description_analysis.required_technical_skills)
    total_pref_tech = len(job_description_analysis.preferred_technical_skills)
    total_req_soft = len(job_description_analysis.required_soft_skills)
    total_pref_soft = len(job_description_analysis.preferred_soft_skills)

    total_jd_skills = total_req_tech + total_pref_tech + total_req_soft + total_pref_soft
    total_matched_skills = (
        matched_req_tech_count
        + matched_pref_tech_count
        + matched_req_soft_count
        + matched_pref_soft_count
    )

    req_tech_pct = _compute_percentage(matched_req_tech_count, total_req_tech)
    pref_tech_pct = _compute_percentage(matched_pref_tech_count, total_pref_tech)
    overall_pct = _compute_percentage(total_matched_skills, total_jd_skills)

    section_map = _get_section_map(resume_analysis.detected_sections)
    qualification_comparisons = [
        *_compare_education(job_description_analysis.education_requirements, section_map),
        *_compare_certifications(job_description_analysis.certification_requirements, section_map),
        *_compare_experience(job_description_analysis.experience_requirements, section_map),
    ]

    metrics = MatchingMetrics(
        total_required_technical_skills=total_req_tech,
        matched_required_technical_skills=matched_req_tech_count,
        total_preferred_technical_skills=total_pref_tech,
        matched_preferred_technical_skills=matched_pref_tech_count,
        total_required_soft_skills=total_req_soft,
        matched_required_soft_skills=matched_req_soft_count,
        total_preferred_soft_skills=total_pref_soft,
        matched_preferred_soft_skills=matched_pref_soft_count,
        required_technical_match_percentage=req_tech_pct,
        preferred_technical_match_percentage=pref_tech_pct,
        overall_skill_match_percentage=overall_pct,
    )

    return ResumeMatchData(
        resume_id=resume_analysis.resume_id,
        filename=resume_analysis.filename,
        matched_skills=matched_skills,
        missing_skills=missing_skills,
        qualification_comparisons=qualification_comparisons,
        metrics=metrics,
        overall_skill_match_percentage=overall_pct,
    )
