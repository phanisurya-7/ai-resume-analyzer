"""Deterministic rule-based skill extraction engine for resume sections."""

import re
from dataclasses import dataclass
from typing import Literal

from app.resume.schemas import (
    DetectedSection,
    ExtractedSkill,
    SectionDetectionResult,
    SkillExtractionResult,
)

SkillType = Literal["technical", "soft"]

# Priority order for section inspection (skills sections first, then experience/projects).
_INSPECTED_SECTION_ORDER: tuple[str, ...] = (
    "technical_skills",
    "soft_skills",
    "work_experience",
    "internships",
    "projects",
)

_DEDICATED_SECTION_FOR_TYPE: dict[SkillType, str] = {
    "technical": "technical_skills",
    "soft": "soft_skills",
}


@dataclass(frozen=True)
class SkillDefinition:
    """Extensible definition mapping aliases to a canonical skill and category."""

    name: str
    category: str
    skill_type: SkillType
    aliases: tuple[str, ...]


# Maintainable technical skills dictionary organized by category.
TECHNICAL_SKILL_DEFINITIONS: tuple[SkillDefinition, ...] = (
    # Programming languages
    SkillDefinition("Python", "programming_languages", "technical", ("python", "python3", "python 3")),
    SkillDefinition("Java", "programming_languages", "technical", ("java", "core java")),
    SkillDefinition("C++", "programming_languages", "technical", ("c++", "cpp")),
    SkillDefinition("C#", "programming_languages", "technical", ("c#", "csharp")),
    SkillDefinition("JavaScript", "programming_languages", "technical", ("javascript", "js", "ecmascript", "es6")),
    SkillDefinition("TypeScript", "programming_languages", "technical", ("typescript", "ts")),
    SkillDefinition("SQL", "programming_languages", "technical", ("sql",)),
    # Backend
    SkillDefinition("FastAPI", "backend", "technical", ("fastapi", "fast api")),
    SkillDefinition("Django", "backend", "technical", ("django", "django rest framework", "drf")),
    SkillDefinition("Flask", "backend", "technical", ("flask",)),
    SkillDefinition(
        "REST API",
        "backend",
        "technical",
        ("rest api", "rest apis", "restful api", "restful apis", "restful"),
    ),
    SkillDefinition("GraphQL", "backend", "technical", ("graphql",)),
    SkillDefinition("Node.js", "backend", "technical", ("node.js", "nodejs", "node js")),
    SkillDefinition("Express.js", "backend", "technical", ("express.js", "expressjs")),
    SkillDefinition("Spring Boot", "backend", "technical", ("spring boot", "springboot")),
    SkillDefinition("SQLAlchemy", "backend", "technical", ("sqlalchemy",)),
    SkillDefinition("Pydantic", "backend", "technical", ("pydantic",)),
    # Frontend
    SkillDefinition("HTML", "frontend", "technical", ("html", "html5")),
    SkillDefinition("CSS", "frontend", "technical", ("css", "css3")),
    SkillDefinition("React", "frontend", "technical", ("react", "reactjs", "react.js")),
    SkillDefinition("Angular", "frontend", "technical", ("angular", "angularjs")),
    SkillDefinition("Vue.js", "frontend", "technical", ("vue.js", "vuejs", "vue")),
    SkillDefinition("Next.js", "frontend", "technical", ("next.js", "nextjs")),
    SkillDefinition("Tailwind CSS", "frontend", "technical", ("tailwind css", "tailwindcss", "tailwind")),
    SkillDefinition("Vite", "frontend", "technical", ("vite",)),
    # Databases
    SkillDefinition("MySQL", "databases", "technical", ("mysql",)),
    SkillDefinition("PostgreSQL", "databases", "technical", ("postgresql", "postgres")),
    SkillDefinition("MongoDB", "databases", "technical", ("mongodb", "mongo")),
    SkillDefinition("SQLite", "databases", "technical", ("sqlite", "sqlite3")),
    SkillDefinition("Redis", "databases", "technical", ("redis",)),
    SkillDefinition("Supabase", "databases", "technical", ("supabase",)),
    # Data and AI
    SkillDefinition("Pandas", "data_and_ai", "technical", ("pandas",)),
    SkillDefinition("NumPy", "data_and_ai", "technical", ("numpy",)),
    SkillDefinition("TensorFlow", "data_and_ai", "technical", ("tensorflow",)),
    SkillDefinition("PyTorch", "data_and_ai", "technical", ("pytorch",)),
    SkillDefinition("Scikit-learn", "data_and_ai", "technical", ("scikit-learn", "sklearn", "scikit learn")),
    SkillDefinition("Machine Learning", "data_and_ai", "technical", ("machine learning",)),
    SkillDefinition("Deep Learning", "data_and_ai", "technical", ("deep learning",)),
    SkillDefinition("NLP", "data_and_ai", "technical", ("nlp", "natural language processing")),
    SkillDefinition("Generative AI", "data_and_ai", "technical", ("generative ai", "genai", "gen ai")),
    SkillDefinition(
        "RAG",
        "data_and_ai",
        "technical",
        ("rag", "retrieval augmented generation", "retrieval-augmented generation"),
    ),
    # Tools & Cloud
    SkillDefinition("Git", "tools", "technical", ("git",)),
    SkillDefinition("GitHub", "tools", "technical", ("github",)),
    SkillDefinition("Docker", "tools", "technical", ("docker",)),
    SkillDefinition("Kubernetes", "tools", "technical", ("kubernetes", "k8s")),
    SkillDefinition("Postman", "tools", "technical", ("postman",)),
    SkillDefinition("Linux", "tools", "technical", ("linux",)),
    SkillDefinition("AWS", "tools", "technical", ("aws", "amazon web services")),
    SkillDefinition("CI/CD", "tools", "technical", ("ci/cd", "ci cd", "continuous integration")),
    SkillDefinition("Pytest", "tools", "technical", ("pytest",)),
)

# Maintainable soft skills dictionary.
SOFT_SKILL_DEFINITIONS: tuple[SkillDefinition, ...] = (
    SkillDefinition(
        "Communication",
        "soft_skills",
        "soft",
        ("communication", "written communication", "verbal communication", "interpersonal communication"),
    ),
    SkillDefinition(
        "Teamwork",
        "soft_skills",
        "soft",
        ("teamwork", "team collaboration", "collaboration", "cross-functional collaboration"),
    ),
    SkillDefinition(
        "Problem Solving",
        "soft_skills",
        "soft",
        ("problem solving", "problem-solving", "analytical thinking", "troubleshooting"),
    ),
    SkillDefinition(
        "Leadership",
        "soft_skills",
        "soft",
        ("leadership", "team leadership", "mentorship", "mentoring"),
    ),
    SkillDefinition("Adaptability", "soft_skills", "soft", ("adaptability", "flexibility")),
    SkillDefinition(
        "Time Management",
        "soft_skills",
        "soft",
        ("time management", "prioritization"),
    ),
    SkillDefinition("Critical Thinking", "soft_skills", "soft", ("critical thinking",)),
    SkillDefinition("Attention to Detail", "soft_skills", "soft", ("attention to detail",)),
)


def _compile_skill_pattern(aliases: tuple[str, ...]) -> re.Pattern[str]:
    """Compile a case-insensitive boundary-aware regex for a skill's aliases."""
    # Sort longest aliases first so multi-word phrases match ahead of short tokens.
    ordered_aliases = sorted(aliases, key=len, reverse=True)
    escaped = [re.escape(alias).replace(r"\ ", r"\s+") for alias in ordered_aliases]
    alternation = "|".join(escaped)
    return re.compile(
        rf"(?<![A-Za-z0-9_+#.])(?:{alternation})(?![A-Za-z0-9_+#])",
        re.IGNORECASE,
    )


@dataclass(frozen=True)
class _CompiledSkill:
    definition: SkillDefinition
    pattern: re.Pattern[str]


_COMPILED_TECHNICAL_SKILLS: tuple[_CompiledSkill, ...] = tuple(
    _CompiledSkill(defn, _compile_skill_pattern(defn.aliases))
    for defn in TECHNICAL_SKILL_DEFINITIONS
)

_COMPILED_SOFT_SKILLS: tuple[_CompiledSkill, ...] = tuple(
    _CompiledSkill(defn, _compile_skill_pattern(defn.aliases))
    for defn in SOFT_SKILL_DEFINITIONS
)


def _calculate_confidence(skill_type: SkillType, source_sections: list[str]) -> float:
    """Compute a deterministic extraction confidence score from section provenance."""
    dedicated = _DEDICATED_SECTION_FOR_TYPE[skill_type]
    if dedicated in source_sections:
        return 1.0
    if len(source_sections) >= 2:
        return 0.95
    return 0.9


def _collect_skills(
    compiled_skills: tuple[_CompiledSkill, ...],
    ordered_sections: list[DetectedSection],
) -> list[ExtractedSkill]:
    """Match compiled skill definitions across prioritized sections without duplicates."""
    extracted: list[ExtractedSkill] = []

    for item in compiled_skills:
        matched_sections: list[str] = []
        for section in ordered_sections:
            if item.pattern.search(section.content):
                if section.section_name not in matched_sections:
                    matched_sections.append(section.section_name)

        if not matched_sections:
            continue

        extracted.append(
            ExtractedSkill(
                name=item.definition.name,
                category=item.definition.category,
                source_sections=matched_sections,
                confidence=_calculate_confidence(
                    item.definition.skill_type,
                    matched_sections,
                ),
            )
        )

    return extracted


def match_skills_in_text(
    text: str,
) -> tuple[list[SkillDefinition], list[SkillDefinition]]:
    """Return deduplicated technical and soft skill definitions matched in plain text."""
    if not text or not text.strip():
        return [], []

    technical = [
        item.definition
        for item in _COMPILED_TECHNICAL_SKILLS
        if item.pattern.search(text)
    ]
    soft = [
        item.definition
        for item in _COMPILED_SOFT_SKILLS
        if item.pattern.search(text)
    ]
    return technical, soft


def extract_skills_from_sections(
    sections: SectionDetectionResult | list[DetectedSection],
) -> SkillExtractionResult:
    """Extract deduplicated technical and soft skills from detected resume sections.

    Prioritizes ``technical_skills`` and ``soft_skills`` sections, then inspects
    ``work_experience``, ``internships``, and ``projects`` for explicitly mentioned
    skills without fabricating or inferring skills from titles.
    """
    section_list = (
        sections.detected_sections
        if isinstance(sections, SectionDetectionResult)
        else sections
    )

    if not section_list:
        return SkillExtractionResult(technical_skills=[], soft_skills=[])

    section_priority = {
        name: index for index, name in enumerate(_INSPECTED_SECTION_ORDER)
    }
    relevant_sections = [
        section
        for section in section_list
        if section.section_name in section_priority and section.content.strip()
    ]
    relevant_sections.sort(key=lambda s: section_priority[s.section_name])

    if not relevant_sections:
        return SkillExtractionResult(technical_skills=[], soft_skills=[])

    technical_skills = _collect_skills(_COMPILED_TECHNICAL_SKILLS, relevant_sections)
    soft_skills = _collect_skills(_COMPILED_SOFT_SKILLS, relevant_sections)

    return SkillExtractionResult(
        technical_skills=technical_skills,
        soft_skills=soft_skills,
    )
