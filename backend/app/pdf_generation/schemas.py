"""Pydantic validation schemas for tailored resume PDF generation."""

import re

from pydantic import BaseModel, ConfigDict, Field, StrictStr, field_validator, model_validator

MAX_CANDIDATE_NAME_LENGTH = 150
MAX_CONTACT_ITEMS = 10
MAX_CONTACT_ITEM_LENGTH = 200
MAX_SUMMARY_LENGTH = 5000
MAX_SKILL_NAME_LENGTH = 100
MAX_SKILLS_PER_GROUP = 100
MAX_EXPERIENCE_ENTRIES = 30
# Combined role/company/location/date/team headers can legitimately exceed 300 chars.
MAX_EXPERIENCE_HEADER_LENGTH = 1000
MAX_BULLETS_PER_ENTRY = 30
MAX_BULLET_LENGTH = 1000
MAX_PROJECTS_COUNT = 30
MAX_PROJECT_TITLE_LENGTH = 200
MAX_PROJECT_DESCRIPTION_LENGTH = 4000
MAX_PROJECT_TECHNOLOGIES = 40
MAX_PRESERVED_SECTION_LENGTH = 5000
MAX_ADDITIONAL_SECTIONS = 10
MAX_ADDITIONAL_HEADING_LENGTH = 120
MAX_ADDITIONAL_CONTENT_LENGTH = 5000
MAX_TOTAL_PAYLOAD_CHARS = 60000

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _clean_single_line(value: str) -> str:
    """Strip unsafe control characters and normalize single-line whitespace."""
    cleaned = _CONTROL_CHARS_RE.sub("", value)
    return " ".join(cleaned.split()).strip()


def _clean_multiline(value: str) -> str:
    """Strip unsafe control characters while preserving meaningful line breaks."""
    cleaned = _CONTROL_CHARS_RE.sub("", value)
    cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
    lines = [" ".join(line.split()) for line in cleaned.split("\n")]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines).strip()


def _normalize_string_list(values: list[str], *, max_item_len: int, field_label: str) -> list[str]:
    """Clean, validate, and deduplicate a list of string entries while preserving order."""
    normalized: list[str] = []
    seen_lower: set[str] = set()
    for raw in values:
        item = _clean_single_line(raw)
        if not item:
            continue
        if len(item) > max_item_len:
            raise ValueError(f"{field_label} item exceeds maximum length of {max_item_len} characters.")
        key = item.lower()
        if key not in seen_lower:
            seen_lower.add(key)
            normalized.append(item)
    return normalized


class PdfExperienceEntryInput(BaseModel):
    """Validated work experience or internship entry from the editable draft."""

    model_config = ConfigDict(extra="forbid")

    header: StrictStr = Field(default="", max_length=MAX_EXPERIENCE_HEADER_LENGTH)
    bullets: list[StrictStr] = Field(default_factory=list, max_length=MAX_BULLETS_PER_ENTRY)

    @field_validator("header")
    @classmethod
    def validate_header(cls, value: str) -> str:
        cleaned = _clean_single_line(value)
        if "|" not in cleaned:
            return cleaned
        parts: list[str] = []
        seen: set[str] = set()
        for raw_part in cleaned.split("|"):
            part = raw_part.strip()
            if not part:
                continue
            key = part.lower()
            if key not in seen:
                seen.add(key)
                parts.append(part)
        return " | ".join(parts)

    @field_validator("bullets")
    @classmethod
    def validate_bullets(cls, values: list[str]) -> list[str]:
        cleaned: list[str] = []
        for raw in values:
            item = _clean_single_line(raw)
            if not item:
                continue
            if len(item) > MAX_BULLET_LENGTH:
                raise ValueError(
                    f"Experience bullet exceeds maximum length of {MAX_BULLET_LENGTH} characters."
                )
            cleaned.append(item)
        return cleaned


class PdfProjectInput(BaseModel):
    """Validated project item from the editable draft."""

    model_config = ConfigDict(extra="forbid")

    title: StrictStr = Field(default="", max_length=MAX_PROJECT_TITLE_LENGTH)
    description: StrictStr = Field(default="", max_length=MAX_PROJECT_DESCRIPTION_LENGTH)
    technologies: list[StrictStr] = Field(default_factory=list, max_length=MAX_PROJECT_TECHNOLOGIES)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        return _clean_single_line(value)

    @field_validator("description")
    @classmethod
    def validate_description(cls, value: str) -> str:
        return _clean_multiline(value)

    @field_validator("technologies")
    @classmethod
    def validate_technologies(cls, values: list[str]) -> list[str]:
        return _normalize_string_list(
            values,
            max_item_len=MAX_SKILL_NAME_LENGTH,
            field_label="Project technology",
        )


class PdfAdditionalSectionInput(BaseModel):
    """Validated optional additional resume section (e.g., Achievements, Languages)."""

    model_config = ConfigDict(extra="forbid")

    heading: StrictStr = Field(..., min_length=1, max_length=MAX_ADDITIONAL_HEADING_LENGTH)
    content: StrictStr = Field(..., min_length=1, max_length=MAX_ADDITIONAL_CONTENT_LENGTH)

    @field_validator("heading")
    @classmethod
    def validate_heading(cls, value: str) -> str:
        cleaned = _clean_single_line(value)
        if not cleaned:
            raise ValueError("Additional section heading cannot be blank.")
        return cleaned

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        cleaned = _clean_multiline(value)
        if not cleaned:
            raise ValueError("Additional section content cannot be blank.")
        return cleaned


class TailoredResumePdfExportRequest(BaseModel):
    """Validated payload representing the user's current edited resume preview draft."""

    model_config = ConfigDict(extra="forbid")

    candidate_name: StrictStr | None = Field(
        default=None,
        max_length=MAX_CANDIDATE_NAME_LENGTH,
        description="Optional candidate full name. Omit or leave null to omit or use detected header.",
    )
    contact_info: list[StrictStr] | None = Field(
        default=None,
        max_length=MAX_CONTACT_ITEMS,
        description="Optional compact contact details (email, phone, location, links).",
    )
    summary: StrictStr | None = Field(
        default=None,
        max_length=MAX_SUMMARY_LENGTH,
        description="User-edited professional summary text.",
    )
    technical_skills: list[StrictStr] = Field(
        default_factory=list,
        max_length=MAX_SKILLS_PER_GROUP,
        description="Current edited list of technical skills.",
    )
    soft_skills: list[StrictStr] = Field(
        default_factory=list,
        max_length=MAX_SKILLS_PER_GROUP,
        description="Current edited list of soft skills.",
    )
    work_experience: list[PdfExperienceEntryInput] = Field(
        default_factory=list,
        max_length=MAX_EXPERIENCE_ENTRIES,
        description="Current edited list of work experience entries.",
    )
    internships: list[PdfExperienceEntryInput] = Field(
        default_factory=list,
        max_length=MAX_EXPERIENCE_ENTRIES,
        description="Current edited list of internship entries.",
    )
    projects: list[PdfProjectInput] = Field(
        default_factory=list,
        max_length=MAX_PROJECTS_COUNT,
        description="Current edited list of project items.",
    )
    education: StrictStr | None = Field(
        default=None,
        max_length=MAX_PRESERVED_SECTION_LENGTH,
        description="Current edited education text.",
    )
    certifications: StrictStr | None = Field(
        default=None,
        max_length=MAX_PRESERVED_SECTION_LENGTH,
        description="Current edited certifications text.",
    )
    additional_sections: list[PdfAdditionalSectionInput] = Field(
        default_factory=list,
        max_length=MAX_ADDITIONAL_SECTIONS,
        description="Optional supported resume sections such as Achievements, Publications, or Languages.",
    )

    @field_validator("candidate_name")
    @classmethod
    def validate_candidate_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _clean_single_line(value)

    @field_validator("contact_info")
    @classmethod
    def validate_contact_info(cls, values: list[str] | None) -> list[str] | None:
        if values is None:
            return None
        return _normalize_string_list(
            values,
            max_item_len=MAX_CONTACT_ITEM_LENGTH,
            field_label="Contact info",
        )

    @field_validator("summary", "education", "certifications")
    @classmethod
    def validate_multiline_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = _clean_multiline(value)
        return cleaned or None

    @field_validator("technical_skills", "soft_skills")
    @classmethod
    def validate_skills_list(cls, values: list[str]) -> list[str]:
        return _normalize_string_list(
            values,
            max_item_len=MAX_SKILL_NAME_LENGTH,
            field_label="Skill",
        )

    @field_validator("work_experience", "internships")
    @classmethod
    def filter_empty_experience_entries(
        cls,
        entries: list[PdfExperienceEntryInput],
    ) -> list[PdfExperienceEntryInput]:
        return [entry for entry in entries if entry.header or entry.bullets]

    @field_validator("projects")
    @classmethod
    def filter_empty_projects(
        cls,
        projects: list[PdfProjectInput],
    ) -> list[PdfProjectInput]:
        return [proj for proj in projects if proj.title or proj.description or proj.technologies]

    @model_validator(mode="after")
    def validate_non_empty_and_total_size(self) -> "TailoredResumePdfExportRequest":
        has_content = any(
            [
                bool(self.summary),
                bool(self.technical_skills),
                bool(self.soft_skills),
                bool(self.work_experience),
                bool(self.internships),
                bool(self.projects),
                bool(self.education),
                bool(self.certifications),
                bool(self.additional_sections),
            ]
        )
        if not has_content:
            raise ValueError("Cannot generate a PDF from an empty resume draft.")

        total_chars = (
            len(self.candidate_name or "")
            + sum(len(item) for item in (self.contact_info or []))
            + len(self.summary or "")
            + sum(len(s) for s in self.technical_skills)
            + sum(len(s) for s in self.soft_skills)
            + sum(
                len(entry.header) + sum(len(b) for b in entry.bullets)
                for entry in [*self.work_experience, *self.internships]
            )
            + sum(
                len(p.title) + len(p.description) + sum(len(t) for t in p.technologies)
                for p in self.projects
            )
            + len(self.education or "")
            + len(self.certifications or "")
            + sum(len(sec.heading) + len(sec.content) for sec in self.additional_sections)
        )
        if total_chars > MAX_TOTAL_PAYLOAD_CHARS:
            raise ValueError(
                f"Combined resume content exceeds maximum size of {MAX_TOTAL_PAYLOAD_CHARS} characters."
            )
        return self
