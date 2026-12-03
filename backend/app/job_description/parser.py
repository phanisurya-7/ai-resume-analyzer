"""Deterministic rule-based Job Description (JD) analysis engine."""

import re
from dataclasses import dataclass

from app.job_description.schemas import (
    MAX_JOB_DESCRIPTION_LENGTH,
    ExperienceRequirement,
    JobDescriptionAnalysisData,
    JobDescriptionSection,
    JobDescriptionSkill,
)
from app.resume.skill_extractor import SkillDefinition, match_skills_in_text

_JD_SECTION_ALIASES: dict[str, tuple[str, ...]] = {
    "job_overview": (
        "job overview",
        "overview",
        "about the role",
        "about the job",
        "role overview",
        "position summary",
        "job summary",
        "summary",
        "about us",
        "role description",
        "job description",
    ),
    "responsibilities": (
        "responsibilities",
        "key responsibilities",
        "job responsibilities",
        "duties",
        "duties and responsibilities",
        "what you will do",
        "what you'll do",
        "role responsibilities",
        "primary responsibilities",
    ),
    "required_qualifications": (
        "required qualifications",
        "minimum qualifications",
        "basic qualifications",
        "qualifications",
        "requirements",
        "must have",
        "must haves",
        "who you are",
        "what we are looking for",
        "what we're looking for",
    ),
    "required_skills": (
        "required skills",
        "must have skills",
        "essential skills",
        "core skills",
        "technical skills",
        "skills required",
        "skills",
    ),
    "preferred_qualifications": (
        "preferred qualifications",
        "nice to have",
        "desired qualifications",
        "bonus qualifications",
        "additional qualifications",
        "preferred",
        "good to have",
    ),
    "preferred_skills": (
        "preferred skills",
        "desired skills",
        "bonus skills",
        "nice to have skills",
    ),
    "experience": (
        "experience",
        "required experience",
        "work experience",
        "experience requirements",
        "years of experience",
    ),
    "education": (
        "education",
        "educational requirements",
        "academic requirements",
        "education requirements",
    ),
    "certifications": (
        "certifications",
        "certificates",
        "licenses and certifications",
        "required certifications",
        "preferred certifications",
        "certification requirements",
    ),
}

_JD_ALIAS_LOOKUP: dict[str, str] = {
    alias: section_name
    for section_name, aliases in _JD_SECTION_ALIASES.items()
    for alias in aliases
}

_PREFERRED_SECTIONS = frozenset({"preferred_qualifications", "preferred_skills"})
_NON_SKILL_SECTIONS = frozenset({"education", "certifications"})

_HORIZONTAL_WS_RE = re.compile(r"[ \t\f\v]+")
_BULLET_PREFIX_RE = re.compile(r"^(?:[•●▪◦‣∙·\-*]|\d+[.)])\s+")
_WRAPPER_PUNCT_RE = re.compile(r"^[\s:|_\-—–\[\]()#*]+|[\s:|_\-—–\[\]()#*]+$")
_SEPARATOR_RE = re.compile(r"[-_/]+")
_AMPERSAND_RE = re.compile(r"\s*&\s*")
_WHITESPACE_RE = re.compile(r"\s+")
_INLINE_COLON_RE = re.compile(r"^([^:]{2,50}):\s+(.+)$")

_PREFERRED_LINE_RE = re.compile(
    r"\b(?:preferred|nice\s+to\s+have|nice-to-have|bonus|a\s+plus|is\s+a\s+plus|"
    r"desirable|optional|ideally)\b",
    re.IGNORECASE,
)

_EXPERIENCE_RANGE_RE = re.compile(
    r"\b(\d{1,2})\s*(?:-|to|–)\s*(\d{1,2})\s*(?:\+?\s*)?(?:years?|yrs?)\b",
    re.IGNORECASE,
)
_EXPERIENCE_SINGLE_RE = re.compile(
    r"\b(?:(?:minimum|at\s+least)\s+(?:of\s+)?)?(\d{1,2})\s*\+?\s*(?:years?|yrs?)\b",
    re.IGNORECASE,
)

_EDUCATION_LINE_RE = re.compile(
    r"(?:\b(?:bachelor(?:'s)?|master(?:'s)?|ph\.?d\.?|doctorate|associate(?:'s)?\s+degree|"
    r"b\.s\.?|b\.a\.?|b\.?tech|b\.e\.?|m\.s\.?|m\.?tech|mba|degree\s+in|"
    r"diploma\s+in)\b|(?-i:\b(?:BS|BA|MS)\b))",
    re.IGNORECASE,
)

_CERTIFICATION_LINE_RE = re.compile(
    r"\b(?:certified|certification|certificate|aws\s+certified|azure\s+certified|"
    r"google\s+cloud\s+certified|pmp|cissp|cka|ckad|scrum\s+master)\b",
    re.IGNORECASE,
)


class JobDescriptionValidationError(ValueError):
    """Raised when job description input fails validation constraints."""


@dataclass(frozen=True)
class _JDHeadingMatch:
    section_name: str
    heading: str
    inline_content: str | None = None


def normalize_jd_text(raw_text: str) -> str:
    """Normalize line endings and excessive whitespace without altering meaning."""
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ")
    lines: list[str] = []
    previous_blank = False

    for raw_line in text.split("\n"):
        collapsed = _HORIZONTAL_WS_RE.sub(" ", raw_line).strip()
        if not collapsed:
            if lines and not previous_blank:
                lines.append("")
                previous_blank = True
            continue

        lines.append(collapsed)
        previous_blank = False

    while lines and lines[-1] == "":
        lines.pop()

    return "\n".join(lines)


def _normalize_heading_candidate(candidate: str) -> str:
    cleaned = _WRAPPER_PUNCT_RE.sub("", candidate.strip())
    cleaned = _AMPERSAND_RE.sub(" and ", cleaned)
    cleaned = _SEPARATOR_RE.sub(" ", cleaned)
    return _WHITESPACE_RE.sub(" ", cleaned).strip().lower()


def _match_jd_heading(line: str) -> _JDHeadingMatch | None:
    stripped = line.strip()
    if not stripped:
        return None
    if _BULLET_PREFIX_RE.match(stripped):
        return None
    if stripped.endswith((".", "!", "?")):
        return None

    if len(stripped) <= 65:
        normalized = _normalize_heading_candidate(stripped)
        if normalized and len(normalized.split()) <= 6:
            section_name = _JD_ALIAS_LOOKUP.get(normalized)
            if section_name is not None:
                return _JDHeadingMatch(
                    section_name=section_name,
                    heading=_WRAPPER_PUNCT_RE.sub("", stripped),
                )

    inline_match = _INLINE_COLON_RE.match(stripped)
    if inline_match:
        prefix, remainder = inline_match.group(1).strip(), inline_match.group(2).strip()
        if prefix and not prefix[0].islower():
            section_name = _JD_ALIAS_LOOKUP.get(_normalize_heading_candidate(prefix))
            if section_name is not None and remainder:
                return _JDHeadingMatch(
                    section_name=section_name,
                    heading=_WRAPPER_PUNCT_RE.sub("", prefix),
                    inline_content=remainder,
                )

    return None


def _strip_bullet(line: str) -> str:
    return _BULLET_PREFIX_RE.sub("", line.strip()).strip()


def _detect_jd_sections(normalized_text: str) -> tuple[list[JobDescriptionSection], list[str]]:
    """Segment normalized JD text into canonical sections plus any unsectioned lines."""
    lines = normalized_text.split("\n")
    unsectioned_lines: list[str] = []
    raw_sections: list[tuple[_JDHeadingMatch, list[str]]] = []
    current_heading: _JDHeadingMatch | None = None
    current_lines: list[str] = []

    for line in lines:
        heading = _match_jd_heading(line)
        if heading is not None:
            if current_heading is not None:
                raw_sections.append((current_heading, current_lines))
            current_heading = heading
            current_lines = (
                [heading.inline_content] if heading.inline_content is not None else []
            )
            continue

        if current_heading is None:
            unsectioned_lines.append(line)
        else:
            current_lines.append(line)

    if current_heading is not None:
        raw_sections.append((current_heading, current_lines))

    detected_sections: list[JobDescriptionSection] = []
    for match, section_lines in raw_sections:
        content = "\n".join(section_lines).strip()
        if not content:
            continue
        detected_sections.append(
            JobDescriptionSection(
                section_name=match.section_name,
                heading=match.heading,
                content=content,
            )
        )

    return detected_sections, unsectioned_lines


def _extract_jd_skills(
    sections: list[JobDescriptionSection],
    unsectioned_lines: list[str],
) -> tuple[
    list[JobDescriptionSkill],
    list[JobDescriptionSkill],
    list[JobDescriptionSkill],
    list[JobDescriptionSkill],
]:
    """Classify matched technical and soft skills into required vs. preferred buckets."""
    # Map skill key -> (SkillDefinition, required_sections, preferred_sections)
    tech_buckets: dict[str, tuple[SkillDefinition, list[str], list[str]]] = {}
    soft_buckets: dict[str, tuple[SkillDefinition, list[str], list[str]]] = {}

    def record_matches(line_text: str, section_name: str, default_preferred: bool) -> None:
        is_preferred_line = default_preferred or bool(_PREFERRED_LINE_RE.search(line_text))
        tech_defs, soft_defs = match_skills_in_text(line_text)

        for bucket_map, defs in ((tech_buckets, tech_defs), (soft_buckets, soft_defs)):
            for defn in defs:
                if defn.name not in bucket_map:
                    bucket_map[defn.name] = (defn, [], [])
                _, req_secs, pref_secs = bucket_map[defn.name]
                target = pref_secs if is_preferred_line else req_secs
                if section_name not in target:
                    target.append(section_name)

    for line in unsectioned_lines:
        if line.strip():
            record_matches(line, "general", default_preferred=False)

    for section in sections:
        if section.section_name in _NON_SKILL_SECTIONS:
            continue
        is_pref_section = section.section_name in _PREFERRED_SECTIONS
        for line in section.content.split("\n"):
            if line.strip():
                record_matches(line, section.section_name, default_preferred=is_pref_section)

    def build_lists(
        bucket_map: dict[str, tuple[SkillDefinition, list[str], list[str]]],
    ) -> tuple[list[JobDescriptionSkill], list[JobDescriptionSkill]]:
        required: list[JobDescriptionSkill] = []
        preferred: list[JobDescriptionSkill] = []
        for defn, req_secs, pref_secs in bucket_map.values():
            if req_secs:
                required.append(
                    JobDescriptionSkill(
                        name=defn.name,
                        category=defn.category,
                        requirement_level="required",
                        source_sections=req_secs,
                    )
                )
            elif pref_secs:
                preferred.append(
                    JobDescriptionSkill(
                        name=defn.name,
                        category=defn.category,
                        requirement_level="preferred",
                        source_sections=pref_secs,
                    )
                )
        return required, preferred

    req_tech, pref_tech = build_lists(tech_buckets)
    req_soft, pref_soft = build_lists(soft_buckets)
    return req_tech, pref_tech, req_soft, pref_soft


def _extract_responsibilities(sections: list[JobDescriptionSection]) -> list[str]:
    """Extract explicit responsibility items from detected responsibilities sections."""
    items: list[str] = []
    seen: set[str] = set()

    for section in sections:
        if section.section_name != "responsibilities":
            continue
        for line in section.content.split("\n"):
            cleaned = _strip_bullet(line)
            if cleaned and cleaned not in seen:
                items.append(cleaned)
                seen.add(cleaned)

    return items


def _parse_years(line: str) -> tuple[int | None, int | None]:
    range_match = _EXPERIENCE_RANGE_RE.search(line)
    if range_match:
        low, high = int(range_match.group(1)), int(range_match.group(2))
        if low <= high:
            return low, high
        return high, low

    single_match = _EXPERIENCE_SINGLE_RE.search(line)
    if single_match:
        return int(single_match.group(1)), None

    return None, None


def _extract_experience_requirements(
    sections: list[JobDescriptionSection],
    unsectioned_lines: list[str],
) -> list[ExperienceRequirement]:
    """Extract explicit years/experience requirement statements without inventing values."""
    results: list[ExperienceRequirement] = []
    seen: set[str] = set()

    def inspect_line(line: str, in_exp_section: bool, is_pref_section: bool) -> None:
        cleaned = _strip_bullet(line)
        if not cleaned or cleaned in seen:
            return
        min_yrs, max_yrs = _parse_years(cleaned)
        if in_exp_section or min_yrs is not None:
            is_pref = is_pref_section or bool(_PREFERRED_LINE_RE.search(cleaned))
            results.append(
                ExperienceRequirement(
                    requirement_text=cleaned,
                    minimum_years=min_yrs,
                    maximum_years=max_yrs,
                    is_preferred=is_pref,
                )
            )
            seen.add(cleaned)

    for line in unsectioned_lines:
        inspect_line(line, in_exp_section=False, is_pref_section=False)

    for section in sections:
        in_exp = section.section_name == "experience"
        is_pref = section.section_name in _PREFERRED_SECTIONS
        for line in section.content.split("\n"):
            inspect_line(line, in_exp_section=in_exp, is_pref_section=is_pref)

    return results


def _extract_pattern_requirements(
    sections: list[JobDescriptionSection],
    unsectioned_lines: list[str],
    dedicated_section: str,
    pattern: re.Pattern[str],
) -> list[str]:
    """Extract lines from a dedicated section or matching explicit requirement patterns."""
    results: list[str] = []
    seen: set[str] = set()

    def maybe_add(line: str, force: bool) -> None:
        cleaned = _strip_bullet(line)
        if not cleaned or cleaned in seen:
            return
        if force or pattern.search(cleaned):
            results.append(cleaned)
            seen.add(cleaned)

    for line in unsectioned_lines:
        maybe_add(line, force=False)

    for section in sections:
        is_dedicated = section.section_name == dedicated_section
        for line in section.content.split("\n"):
            maybe_add(line, force=is_dedicated)

    return results


def analyze_job_description(job_description_text: str) -> JobDescriptionAnalysisData:
    """Deterministically parse a job description into structured requirements.

    Args:
        job_description_text: Raw job description plain text.

    Returns:
        ``JobDescriptionAnalysisData`` containing sections, required/preferred skills,
        responsibilities, and explicit experience/education/certification requirements.
    """
    if not isinstance(job_description_text, str) or not job_description_text.strip():
        raise JobDescriptionValidationError("Job description text must not be empty.")

    if len(job_description_text) > MAX_JOB_DESCRIPTION_LENGTH:
        raise JobDescriptionValidationError(
            f"Job description text must not exceed {MAX_JOB_DESCRIPTION_LENGTH} characters."
        )

    normalized_text = normalize_jd_text(job_description_text)
    sections, unsectioned_lines = _detect_jd_sections(normalized_text)
    req_tech, pref_tech, req_soft, pref_soft = _extract_jd_skills(
        sections, unsectioned_lines
    )

    responsibilities = _extract_responsibilities(sections)
    experience_requirements = _extract_experience_requirements(
        sections, unsectioned_lines
    )
    education_requirements = _extract_pattern_requirements(
        sections=sections,
        unsectioned_lines=unsectioned_lines,
        dedicated_section="education",
        pattern=_EDUCATION_LINE_RE,
    )
    certification_requirements = _extract_pattern_requirements(
        sections=sections,
        unsectioned_lines=unsectioned_lines,
        dedicated_section="certifications",
        pattern=_CERTIFICATION_LINE_RE,
    )

    return JobDescriptionAnalysisData(
        normalized_text=normalized_text,
        character_count=len(normalized_text),
        detected_sections=sections,
        required_technical_skills=req_tech,
        preferred_technical_skills=pref_tech,
        required_soft_skills=req_soft,
        preferred_soft_skills=pref_soft,
        responsibilities=responsibilities,
        experience_requirements=experience_requirements,
        education_requirements=education_requirements,
        certification_requirements=certification_requirements,
    )
