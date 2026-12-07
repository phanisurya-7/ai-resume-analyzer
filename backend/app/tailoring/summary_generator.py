"""AI-assisted professional summary generator with strict anti-fabrication safeguards."""

import logging
import re

from sqlalchemy.orm import Session

from app.ai import (
    MAX_AI_PROMPT_CHARS,
    AIProvider,
    build_validated_ai_request,
    get_ai_provider,
)
from app.core.text_utils import clean_single_line
from app.job_description.schemas import JobDescriptionAnalysisData
from app.matching.schemas import ResumeMatchData
from app.resume.schemas import DetectedSection, ResumeAnalysisData
from app.resume.skill_extractor import match_skills_in_text
from app.tailoring.schemas import TailoredSummary
from app.usage import UNSET_DB, TailoringExecutionState, execute_budgeted_ai_generation

logger = logging.getLogger(__name__)

_MIN_AI_SUMMARY_CHARS = 15
_MAX_AI_SUMMARY_CHARS = 1200
_SUMMARY_SECTION_NAMES: tuple[str, ...] = ("professional_summary", "career_objective")
_EVIDENCE_EXCERPT_SECTIONS: tuple[str, ...] = (
    "work_experience",
    "internships",
    "projects",
    "education",
    "certifications",
)

_NUMBER_TOKEN_RE = re.compile(r"(?<!\w)\d+(?:[.,]\d+)*[%x+]?")
_YEARS_PHRASE_RE = re.compile(
    r"\b(?:one|two|three|four|five|six|seven|eight|nine|ten|\d+\+?)\s+years?\b",
    re.IGNORECASE,
)
_WORD_TOKEN_RE = re.compile(r"[a-zA-Z0-9]+")
_META_CHATTER_RE = re.compile(
    r"(?:as an ai\b|i cannot\b|here is\b|professional summary\s*:|\[insert\b|<[^>]+>)",
    re.IGNORECASE,
)
_QUALIFICATION_TOKENS: tuple[str, ...] = (
    "bachelor",
    "master",
    "phd",
    "doctorate",
    "mba",
    "b.s.",
    "m.s.",
    "b.sc.",
    "m.sc.",
    "b.tech",
    "m.tech",
    "associate degree",
    "diploma",
    "certified",
    "certification",
    "licensed",
    "pmp",
    "cissp",
    "cka",
)
_TITLE_SENIORITY_TOKENS: tuple[str, ...] = (
    "senior",
    "principal",
    "staff",
    "lead",
    "architect",
    "director",
    "manager",
    "vp",
    "cto",
    "chief",
)

_SUMMARY_SYSTEM_INSTRUCTION = (
    "You write concise, factual professional resume summaries (2 to 3 plain-text sentences). "
    "Use ONLY facts explicitly present in the provided resume sections and verified skills. "
    "NEVER invent or assume years of experience, job titles, seniority levels, skills, "
    "degrees, certifications, awards, achievements, or numeric performance metrics. "
    "Do NOT include missing job description skills that the candidate does not already have. "
    "Return plain paragraph text with no headings, markdown, or bullet points."
)


def _find_summary_section(resume_analysis: ResumeAnalysisData) -> DetectedSection | None:
    by_name = {sec.section_name: sec for sec in resume_analysis.detected_sections}
    for name in _SUMMARY_SECTION_NAMES:
        sec = by_name.get(name)
        if sec is not None and sec.content.strip():
            return sec
    return None


def _build_deterministic_summary(
    resume_analysis: ResumeAnalysisData,
    matching_result: ResumeMatchData,
) -> TailoredSummary:
    """Build deterministic fallback summary strictly from verified resume content."""
    existing_sec = _find_summary_section(resume_analysis)
    matched_tech = [
        m.name for m in matching_result.matched_skills if m.skill_type == "technical"
    ]
    matched_soft = [
        m.name for m in matching_result.matched_skills if m.skill_type == "soft"
    ]
    matched_combined = [*matched_tech, *matched_soft]

    if existing_sec is not None:
        original_clean = clean_single_line(existing_sec.content)
        sources = [existing_sec.section_name]

        unmentioned_matched = [
            name
            for name in matched_combined
            if name.lower() not in original_clean.lower()
        ]
        if unmentioned_matched:
            highlighted = ", ".join(unmentioned_matched[:6])
            for match in matching_result.matched_skills:
                if match.name in unmentioned_matched[:6]:
                    for src in match.resume_evidence_sections:
                        if src not in sources:
                            sources.append(src)
            tailored = (
                f"{original_clean.rstrip('.')}."
                f" Verified job-aligned capabilities include {highlighted}."
            )
            return TailoredSummary(
                original_text=existing_sec.content,
                tailored_text=tailored,
                status="rewritten",
                source_sections=sources,
                change_explanation=(
                    "Appended verified job-matching skills from the candidate's resume "
                    "without adding unverified claims or years."
                ),
                requires_user_review=True,
            )

        return TailoredSummary(
            original_text=existing_sec.content,
            tailored_text=original_clean,
            status="retained",
            source_sections=sources,
            change_explanation=(
                "Retained original summary; existing text already reflects verified "
                "job-aligned strengths."
            ),
            requires_user_review=True,
        )

    verified_skills = matched_combined or [
        s.name for s in resume_analysis.technical_skills[:6]
    ]
    if not verified_skills:
        return TailoredSummary(
            original_text=None,
            tailored_text=None,
            status="insufficient_evidence",
            source_sections=[],
            change_explanation=(
                "No summary section or verified skills were found in the resume; "
                "summary generation skipped to avoid fabrication."
            ),
            requires_user_review=True,
        )

    skill_sources: list[str] = []
    for skill_obj in (*resume_analysis.technical_skills, *resume_analysis.soft_skills):
        if skill_obj.name in verified_skills[:6]:
            for src in skill_obj.source_sections:
                if src not in skill_sources:
                    skill_sources.append(src)

    skills_phrase = ", ".join(verified_skills[:6])
    drafted = f"Candidate with verified background in {skills_phrase}."
    return TailoredSummary(
        original_text=None,
        tailored_text=drafted,
        status="rewritten",
        source_sections=skill_sources,
        change_explanation=(
            "Generated a concise factual summary using only verified skills extracted "
            "from the resume, with no invented years or achievements."
        ),
        requires_user_review=True,
    )


def _contains_whole_phrase(text_lower: str, phrase_lower: str) -> bool:
    if not phrase_lower:
        return False
    pattern = rf"(?<!\w){re.escape(phrase_lower)}(?!\w)"
    return bool(re.search(pattern, text_lower))


def _build_resume_grounding_corpus(resume_analysis: ResumeAnalysisData) -> str:
    parts = [sec.content for sec in resume_analysis.detected_sections if sec.content.strip()]
    parts.extend(s.name for s in (*resume_analysis.technical_skills, *resume_analysis.soft_skills))
    return "\n".join(parts)


def _build_allowed_summary_skills(
    resume_analysis: ResumeAnalysisData,
    matching_result: ResumeMatchData,
) -> set[str]:
    """Collect verified resume skills from extracted skills and non-contact resume sections."""
    allowed_skills = {
        s.name.lower()
        for s in (*resume_analysis.technical_skills, *resume_analysis.soft_skills)
    }

    evidence_sections_text = "\n".join(
        sec.content
        for sec in resume_analysis.detected_sections
        if sec.section_name != "personal_information" and sec.content.strip()
    )
    if evidence_sections_text:
        section_tech, section_soft = match_skills_in_text(evidence_sections_text)
        allowed_skills.update(
            skill.name.lower() for skill in (*section_tech, *section_soft)
        )

    for match in matching_result.matched_skills:
        if any(
            sec_name.strip() and sec_name != "personal_information"
            for sec_name in match.resume_evidence_sections
        ):
            allowed_skills.add(match.name.lower())

    return allowed_skills


def validate_generated_summary(
    candidate_text: str,
    *,
    resume_analysis: ResumeAnalysisData,
    matching_result: ResumeMatchData,
) -> tuple[bool, str | None]:
    """Validate that an AI-generated summary introduces no fabricated claims."""
    cleaned = clean_single_line(candidate_text)
    if len(cleaned) < _MIN_AI_SUMMARY_CHARS or len(cleaned) > _MAX_AI_SUMMARY_CHARS:
        return False, "Generated summary length fell outside safe bounds."
    if _META_CHATTER_RE.search(cleaned):
        return False, "Generated summary contained AI meta-text or placeholder markup."

    corpus = _build_resume_grounding_corpus(resume_analysis)
    corpus_lower = corpus.lower()
    cleaned_lower = cleaned.lower()

    allowed_skills = _build_allowed_summary_skills(resume_analysis, matching_result)
    tech_found, soft_found = match_skills_in_text(cleaned)
    for detected_skill in (*tech_found, *soft_found):
        if detected_skill.name.lower() not in allowed_skills:
            return False, "Summary referenced unverified technical or soft skills."

    for missing in matching_result.missing_skills:
        if _contains_whole_phrase(cleaned_lower, missing.name.lower()) and not _contains_whole_phrase(
            corpus_lower, missing.name.lower()
        ):
            return False, "Summary included a missing job description skill."

    corpus_numbers = set(_NUMBER_TOKEN_RE.findall(corpus))
    for num_token in _NUMBER_TOKEN_RE.findall(cleaned):
        if num_token not in corpus_numbers:
            return False, "Summary introduced numeric metrics not present in the resume."

    for years_phrase in _YEARS_PHRASE_RE.findall(cleaned_lower):
        normalized_phrase = clean_single_line(years_phrase).lower()
        if normalized_phrase not in corpus_lower:
            return False, "Summary introduced unsupported years-of-experience phrasing."

    for cred_token in _QUALIFICATION_TOKENS:
        if _contains_whole_phrase(cleaned_lower, cred_token) and not _contains_whole_phrase(
            corpus_lower, cred_token
        ):
            return False, "Summary introduced unsupported degree or certification terminology."

    for title_token in _TITLE_SENIORITY_TOKENS:
        if _contains_whole_phrase(cleaned_lower, title_token) and not _contains_whole_phrase(
            corpus_lower, title_token
        ):
            return False, "Summary introduced an unverified title or seniority qualifier."

    corpus_words = {w.lower() for w in _WORD_TOKEN_RE.findall(corpus) if len(w) >= 3}
    summary_words = {w.lower() for w in _WORD_TOKEN_RE.findall(cleaned) if len(w) >= 3}
    if corpus_words and not (corpus_words & summary_words):
        return False, "Summary had no grounded lexical overlap with verified resume evidence."

    return True, None


def _build_summary_prompt(
    resume_analysis: ResumeAnalysisData,
    job_description_analysis: JobDescriptionAnalysisData,
    matching_result: ResumeMatchData,
) -> str:
    existing_sec = _find_summary_section(resume_analysis)
    required_matched = [
        m.name for m in matching_result.matched_skills if m.requirement_level == "required"
    ]
    preferred_matched = [
        m.name for m in matching_result.matched_skills if m.requirement_level == "preferred"
    ]
    all_resume_skills = [
        s.name for s in (*resume_analysis.technical_skills, *resume_analysis.soft_skills)
    ]

    evidence_blocks: list[str] = []
    by_name = {sec.section_name: sec for sec in resume_analysis.detected_sections}
    for sec_name in _EVIDENCE_EXCERPT_SECTIONS:
        sec = by_name.get(sec_name)
        if sec is not None and sec.content.strip():
            excerpt = clean_single_line(sec.content)[:400]
            evidence_blocks.append(f"- {sec_name}: {excerpt}")

    jd_excerpt = clean_single_line(job_description_analysis.normalized_text)[:1200]

    lines = [
        "Verified Resume Information:",
        f"- Existing Summary/Objective: {clean_single_line(existing_sec.content) if existing_sec else 'None provided'}",
        f"- Matched Required JD Skills: {', '.join(required_matched) if required_matched else 'None'}",
        f"- Matched Preferred JD Skills: {', '.join(preferred_matched) if preferred_matched else 'None'}",
        f"- All Verified Resume Skills: {', '.join(all_resume_skills) if all_resume_skills else 'None'}",
    ]
    if evidence_blocks:
        lines.append("- Verified Resume Sections:")
        lines.extend(evidence_blocks)
    lines.extend(
        [
            "",
            "Target Job Description Context (use ONLY to prioritize existing verified strengths):",
            jd_excerpt,
        ]
    )
    return "\n".join(lines)


def _collect_ai_source_sections(
    resume_analysis: ResumeAnalysisData,
    matching_result: ResumeMatchData,
    summary_text: str,
) -> list[str]:
    sources: list[str] = []
    existing_sec = _find_summary_section(resume_analysis)
    if existing_sec is not None:
        sources.append(existing_sec.section_name)

    summary_lower = summary_text.lower()
    for match in matching_result.matched_skills:
        if _contains_whole_phrase(summary_lower, match.name.lower()):
            for src in match.resume_evidence_sections:
                if src not in sources:
                    sources.append(src)

    for skill in (*resume_analysis.technical_skills, *resume_analysis.soft_skills):
        if _contains_whole_phrase(summary_lower, skill.name.lower()):
            for src in skill.source_sections:
                if src not in sources:
                    sources.append(src)

    return sources


def generate_professional_summary(
    *,
    resume_analysis: ResumeAnalysisData,
    job_description_analysis: JobDescriptionAnalysisData,
    matching_result: ResumeMatchData,
    ai_provider: AIProvider | None = None,
    db: Session | object | None = UNSET_DB,
    execution_state: TailoringExecutionState | None = None,
) -> TailoredSummary:
    """Generate a job-aligned summary using Gemini when active, with deterministic fallback."""
    deterministic = _build_deterministic_summary(resume_analysis, matching_result)
    if deterministic.status == "insufficient_evidence":
        return deterministic

    provider = ai_provider if ai_provider is not None else get_ai_provider()
    if provider.provider_name == "none":
        return deterministic

    if not provider.is_configured():
        logger.warning("AI summary skipped because %s provider is not configured.", provider.provider_name)
        if execution_state is not None:
            execution_state.provider_error = True
        return deterministic.model_copy(
            update={
                "change_explanation": (
                    f"{deterministic.change_explanation} "
                    "(AI summary unavailable; used deterministic fallback.)"
                )
            }
        )

    prompt = _build_summary_prompt(resume_analysis, job_description_analysis, matching_result)
    request = build_validated_ai_request(
        prompt=prompt,
        system_instruction=_SUMMARY_SYSTEM_INSTRUCTION,
        temperature=0.2,
        max_output_tokens=300,
        response_mime_type="text/plain",
    )
    if request is None:
        logger.warning(
            "AI summary skipped because prompt length (%d) exceeded limit (%d).",
            len(prompt),
            MAX_AI_PROMPT_CHARS,
        )
        if execution_state is not None:
            execution_state.input_too_large = True
        return deterministic.model_copy(
            update={
                "change_explanation": (
                    f"{deterministic.change_explanation} "
                    "(AI improvement was skipped because the request exceeded the supported input size; "
                    "deterministic fallback applied.)"
                )
            }
        )

    exec_outcome = execute_budgeted_ai_generation(
        provider=provider,
        request=request,
        db=db,
    )
    if exec_outcome.status == "budget_exhausted":
        if execution_state is not None:
            execution_state.budget_exhausted = True
        return deterministic.model_copy(
            update={
                "change_explanation": (
                    f"{deterministic.change_explanation} "
                    "(AI generation was skipped because the daily budget was exhausted; deterministic fallback used.)"
                )
            }
        )
    if exec_outcome.status == "db_unavailable":
        if execution_state is not None:
            execution_state.db_unavailable = True
        return deterministic.model_copy(
            update={
                "change_explanation": (
                    f"{deterministic.change_explanation} "
                    "(AI generation was unavailable because usage could not be verified; deterministic fallback used.)"
                )
            }
        )
    if exec_outcome.status == "provider_error" or exec_outcome.result is None:
        if execution_state is not None:
            execution_state.provider_error = True
        exc = exec_outcome.error
        logger.warning(
            "AI summary generation failed (%s, status=%s); using deterministic fallback.",
            type(exc).__name__ if exc is not None else "UnknownError",
            exc.status_code if exc is not None else None,
        )
        return deterministic.model_copy(
            update={
                "change_explanation": (
                    f"{deterministic.change_explanation} "
                    "(AI provider unavailable; used deterministic fallback.)"
                )
            }
        )
    result = exec_outcome.result

    cleaned_ai = clean_single_line(result.text).strip('"\'')
    cleaned_ai = re.sub(r"^(?:[-*•]\s+)", "", cleaned_ai).strip()

    is_valid, rejection_reason = validate_generated_summary(
        cleaned_ai,
        resume_analysis=resume_analysis,
        matching_result=matching_result,
    )
    if not is_valid:
        logger.warning("AI summary rejected by anti-fabrication guard: %s", rejection_reason)
        if execution_state is not None:
            execution_state.invalid_ai_output = True
        return deterministic.model_copy(
            update={
                "change_explanation": (
                    f"{deterministic.change_explanation} "
                    "(AI draft rejected by anti-fabrication validation; used deterministic fallback.)"
                )
            }
        )

    existing_sec = _find_summary_section(resume_analysis)
    original_clean = clean_single_line(existing_sec.content) if existing_sec is not None else ""
    summary_status = (
        "retained" if existing_sec is not None and cleaned_ai == original_clean else "rewritten"
    )
    sources = _collect_ai_source_sections(resume_analysis, matching_result, cleaned_ai)
    if not sources and deterministic.source_sections:
        sources = list(deterministic.source_sections)

    return TailoredSummary(
        original_text=existing_sec.content if existing_sec is not None else None,
        tailored_text=cleaned_ai,
        status=summary_status,
        source_sections=sources,
        change_explanation=(
            "Generated job-aligned professional summary via AI using verified resume facts "
            "and anti-fabrication checks. Review before accepting."
        ),
        requires_user_review=True,
    )
