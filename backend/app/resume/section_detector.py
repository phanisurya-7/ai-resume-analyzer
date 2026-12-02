"""Deterministic rule-based resume section detection engine."""

import re
from dataclasses import dataclass

from app.resume.schemas import DetectedSection, SectionDetectionResult

CANONICAL_SECTIONS: tuple[str, ...] = (
    "personal_information",
    "professional_summary",
    "career_objective",
    "technical_skills",
    "soft_skills",
    "work_experience",
    "internships",
    "projects",
    "education",
    "certifications",
    "achievements",
    "publications",
    "languages",
    "interests",
)

# Maps canonical section_name -> tuple of (normalized_alias, confidence_score).
_SECTION_ALIAS_DEFINITIONS: dict[str, tuple[tuple[str, float], ...]] = {
    "personal_information": (
        ("personal information", 1.0),
        ("personal details", 1.0),
        ("contact information", 1.0),
        ("contact details", 1.0),
        ("contact info", 0.95),
        ("contact", 0.9),
        ("candidate information", 0.95),
    ),
    "professional_summary": (
        ("professional summary", 1.0),
        ("summary", 1.0),
        ("profile", 0.95),
        ("professional profile", 1.0),
        ("career summary", 1.0),
        ("executive summary", 0.95),
        ("about me", 0.95),
        ("overview", 0.9),
    ),
    "career_objective": (
        ("career objective", 1.0),
        ("objective", 1.0),
        ("professional objective", 1.0),
        ("job objective", 0.95),
        ("career goal", 0.95),
        ("career goals", 0.95),
    ),
    "technical_skills": (
        ("technical skills", 1.0),
        ("skills", 1.0),
        ("technologies", 0.95),
        ("technical expertise", 1.0),
        ("core competencies", 0.95),
        ("tech stack", 0.95),
        ("technical proficiencies", 0.95),
        ("skills and technologies", 0.95),
        ("key skills", 0.95),
        ("competencies", 0.9),
    ),
    "soft_skills": (
        ("soft skills", 1.0),
        ("interpersonal skills", 1.0),
        ("personal skills", 0.95),
        ("behavioral skills", 0.95),
        ("communication and leadership skills", 0.9),
    ),
    "work_experience": (
        ("work experience", 1.0),
        ("professional experience", 1.0),
        ("employment history", 1.0),
        ("experience", 1.0),
        ("work history", 1.0),
        ("career history", 0.95),
        ("relevant experience", 0.95),
    ),
    "internships": (
        ("internships", 1.0),
        ("internship", 1.0),
        ("internship experience", 1.0),
        ("industrial training", 0.95),
        ("training and internships", 0.95),
    ),
    "projects": (
        ("projects", 1.0),
        ("academic projects", 1.0),
        ("personal projects", 1.0),
        ("key projects", 1.0),
        ("selected projects", 0.95),
        ("notable projects", 0.95),
        ("technical projects", 0.95),
    ),
    "education": (
        ("education", 1.0),
        ("academic background", 1.0),
        ("educational qualifications", 1.0),
        ("academic qualifications", 0.95),
        ("education and training", 0.95),
        ("academic history", 0.95),
    ),
    "certifications": (
        ("certifications", 1.0),
        ("certificates", 1.0),
        ("professional certifications", 1.0),
        ("licenses and certifications", 0.95),
        ("certifications and licenses", 0.95),
        ("courses and certifications", 0.95),
    ),
    "achievements": (
        ("achievements", 1.0),
        ("accomplishments", 1.0),
        ("honors and awards", 0.95),
        ("awards and achievements", 0.95),
        ("key achievements", 0.95),
        ("awards", 0.95),
        ("honors", 0.9),
    ),
    "publications": (
        ("publications", 1.0),
        ("research publications", 1.0),
        ("papers and publications", 0.95),
        ("research and publications", 0.95),
        ("published papers", 0.95),
    ),
    "languages": (
        ("languages", 1.0),
        ("spoken languages", 0.95),
        ("language proficiency", 0.95),
        ("languages known", 0.95),
    ),
    "interests": (
        ("interests", 1.0),
        ("hobbies", 0.95),
        ("hobbies and interests", 0.95),
        ("personal interests", 0.95),
        ("interests and activities", 0.95),
    ),
}

_ALIAS_LOOKUP: dict[str, tuple[str, float]] = {
    alias: (section_name, confidence)
    for section_name, aliases in _SECTION_ALIAS_DEFINITIONS.items()
    for alias, confidence in aliases
}

_BULLET_LINE_RE = re.compile(r"^(?:[•●▪◦‣∙·\-*]|\d+[.)])\s+")
_WRAPPER_PUNCTUATION_RE = re.compile(r"^[\s:|_\-—–\[\]()#*]+|[\s:|_\-—–\[\]()#*]+$")
_SEPARATOR_NORM_RE = re.compile(r"[-_/]+")
_AMPERSAND_RE = re.compile(r"\s*&\s*")
_WHITESPACE_RE = re.compile(r"\s+")
_INLINE_COLON_RE = re.compile(r"^([^:]{2,45}):\s+(.+)$")

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_PHONE_RE = re.compile(r"(?:\+?\d[\d\s().-]{7,}\d)")
_URL_RE = re.compile(r"(?:https?://|www\.|linkedin\.com/|github\.com/)", re.IGNORECASE)


@dataclass(frozen=True)
class _HeadingMatch:
    section_name: str
    heading: str
    confidence: float
    inline_content: str | None = None


def _normalize_heading_text(candidate: str) -> str:
    """Normalize punctuation, separators, and whitespace for heading comparison."""
    cleaned = _WRAPPER_PUNCTUATION_RE.sub("", candidate.strip())
    cleaned = _AMPERSAND_RE.sub(" and ", cleaned)
    cleaned = _SEPARATOR_NORM_RE.sub(" ", cleaned)
    cleaned = _WHITESPACE_RE.sub(" ", cleaned).strip().lower()
    return cleaned


def _extract_display_heading(raw_line: str) -> str:
    """Return a clean human-readable heading preserving original letter case."""
    return _WRAPPER_PUNCTUATION_RE.sub("", raw_line.strip())


def _match_heading_line(raw_line: str) -> _HeadingMatch | None:
    """Determine whether a single line represents a recognized resume section heading."""
    stripped = raw_line.strip()
    if not stripped:
        return None

    # Bullet items or numbered list items are section content, never section headings.
    if _BULLET_LINE_RE.match(stripped):
        return None

    # Sentences ending in sentence punctuation are prose, not headings.
    if stripped.endswith((".", "!", "?")):
        return None

    # Check standalone heading candidate first (e.g., "TECHNICAL SKILLS:", "Technical Skills |").
    if len(stripped) <= 60:
        normalized = _normalize_heading_text(stripped)
        if normalized and len(normalized.split()) <= 5:
            exact = _ALIAS_LOOKUP.get(normalized)
            if exact is not None:
                section_name, confidence = exact
                return _HeadingMatch(
                    section_name=section_name,
                    heading=_extract_display_heading(stripped),
                    confidence=confidence,
                )

    # Check inline heading with colon (e.g., "Technical Skills: Python, FastAPI").
    inline_match = _INLINE_COLON_RE.match(stripped)
    if inline_match:
        prefix, remainder = inline_match.group(1).strip(), inline_match.group(2).strip()
        # Require uppercase/title-case style prefix so lowercase prose isn't misclassified.
        if prefix and not prefix[0].islower():
            normalized_prefix = _normalize_heading_text(prefix)
            exact = _ALIAS_LOOKUP.get(normalized_prefix)
            if exact is not None and remainder:
                section_name, base_confidence = exact
                return _HeadingMatch(
                    section_name=section_name,
                    heading=_extract_display_heading(prefix),
                    confidence=round(min(base_confidence, 0.9), 2),
                    inline_content=remainder,
                )

    return None


def _looks_like_personal_preamble(lines: list[str], has_following_sections: bool) -> bool:
    """Heuristically check whether leading lines form a contact/header block."""
    non_empty = [line.strip() for line in lines if line.strip()]
    if not non_empty or len(non_empty) > 8:
        return False

    joined = "\n".join(non_empty)
    has_contact_signal = bool(
        _EMAIL_RE.search(joined) or _PHONE_RE.search(joined) or _URL_RE.search(joined)
    )
    if not has_contact_signal:
        return False

    # Avoid capturing long prose paragraphs that happen to mention an email.
    if any(len(line) > 120 for line in non_empty):
        return False

    return has_following_sections or len(non_empty) <= 5


def _join_section_lines(lines: list[str]) -> str:
    """Clean leading/trailing blank lines inside a section while preserving inner format."""
    cleaned = list(lines)
    while cleaned and not cleaned[0].strip():
        cleaned.pop(0)
    while cleaned and not cleaned[-1].strip():
        cleaned.pop()
    return "\n".join(cleaned).strip()


def detect_resume_sections(extracted_text: str) -> SectionDetectionResult:
    """Detect common resume sections and extract their original content deterministically.

    Args:
        extracted_text: Plain text extracted from a PDF resume.

    Returns:
        ``SectionDetectionResult`` with detected sections and missing canonical names.
    """
    if not extracted_text or not extracted_text.strip():
        return SectionDetectionResult(
            detected_sections=[],
            missing_sections=list(CANONICAL_SECTIONS),
        )

    lines = extracted_text.replace("\r\n", "\n").replace("\r", "\n").split("\n")

    preamble_lines: list[str] = []
    raw_sections: list[tuple[_HeadingMatch, list[str]]] = []
    current_heading: _HeadingMatch | None = None
    current_lines: list[str] = []

    for line in lines:
        heading_match = _match_heading_line(line)
        if heading_match is not None:
            if current_heading is not None:
                raw_sections.append((current_heading, current_lines))
            current_heading = heading_match
            current_lines = (
                [heading_match.inline_content]
                if heading_match.inline_content is not None
                else []
            )
            continue

        if current_heading is None:
            preamble_lines.append(line)
        else:
            current_lines.append(line)

    if current_heading is not None:
        raw_sections.append((current_heading, current_lines))

    detected_sections: list[DetectedSection] = []
    seen_sections: set[str] = set()

    has_explicit_personal = any(
        match.section_name == "personal_information" for match, _ in raw_sections
    )
    if not has_explicit_personal and _looks_like_personal_preamble(
        preamble_lines, has_following_sections=bool(raw_sections)
    ):
        preamble_content = _join_section_lines(preamble_lines)
        if preamble_content:
            detected_sections.append(
                DetectedSection(
                    section_name="personal_information",
                    heading="Personal Information",
                    content=preamble_content,
                    confidence=0.85,
                )
            )
            seen_sections.add("personal_information")

    for match, section_lines in raw_sections:
        content = _join_section_lines(section_lines)
        if not content:
            continue

        detected_sections.append(
            DetectedSection(
                section_name=match.section_name,
                heading=match.heading,
                content=content,
                confidence=match.confidence,
            )
        )
        seen_sections.add(match.section_name)

    missing_sections = [
        section_name
        for section_name in CANONICAL_SECTIONS
        if section_name not in seen_sections
    ]

    return SectionDetectionResult(
        detected_sections=detected_sections,
        missing_sections=missing_sections,
    )
