"""Deterministic, fact-preserving resume content tailoring engine."""

import re

from sqlalchemy.orm import Session

from app.ai import AIProvider
from app.core.text_utils import (
    extract_bullet_body,
    is_bullet_line,
    merge_pipe_segment,
)
from app.job_description.schemas import JobDescriptionAnalysisData
from app.matching.schemas import ResumeMatchData
from app.resume.schemas import DetectedSection, ExtractedSkill, ResumeAnalysisData
from app.resume.skill_extractor import match_skills_in_text
from app.tailoring.bullet_improver import improve_experience_entries
from app.tailoring.schemas import (
    GenerationMode,
    PreservedSectionItem,
    SectionGenerationMethod,
    TailoredBullet,
    TailoredExperienceEntry,
    TailoredProjectItem,
    TailoredResumeData,
    TailoredSkillItem,
    TailoredSkillsSection,
    TailoredSummary,
    TailoringGenerationMetadata,
    TailoringStatus,
)
from app.tailoring.summary_generator import generate_professional_summary
from app.usage import UNSET_DB, TailoringExecutionState

_WHITESPACE_RE = re.compile(r"\s+")

_GERUND_TO_PAST: dict[str, str] = {
    "architecting": "Architected",
    "automating": "Automated",
    "building": "Built",
    "configuring": "Configured",
    "creating": "Created",
    "deploying": "Deployed",
    "designing": "Designed",
    "developing": "Developed",
    "engineering": "Engineered",
    "implementing": "Implemented",
    "integrating": "Integrated",
    "leading": "Led",
    "maintaining": "Maintained",
    "managing": "Managed",
    "monitoring": "Monitored",
    "optimizing": "Optimized",
    "supporting": "Supported",
    "testing": "Tested",
    "writing": "Wrote",
}

_RESPONSIBLE_GERUND_RE = re.compile(
    r"^(?:responsible\s+for|tasked\s+with|duties\s+included)\s+([a-zA-Z]+)\b\s*(.*)$",
    re.IGNORECASE,
)
_ASSISTED_RE = re.compile(
    r"^(?:helped\s+(?:with|to)|assisted\s+(?:with|in|on)|worked\s+on|involved\s+in)\s+(.+)$",
    re.IGNORECASE,
)
_HANDLED_RE = re.compile(r"^handled\s+(.+)$", re.IGNORECASE)

_TAILORING_DISCLAIMER = (
    "This tailored draft was generated deterministically from verified resume evidence "
    "without adding missing job description skills or inventing metrics. User review is "
    "required before treating this content as final."
)
_DETERMINISTIC_SECTIONS: tuple[str, ...] = (
    "skills",
    "projects",
    "education",
    "certifications",
)
_FALLBACK_BULLET_MARKERS: tuple[str, ...] = (
    "anti-fabrication validation",
    "no ai revision returned",
    "ai provider",
    "ai bullet improvement",
    "ai improvement was skipped",
    "daily budget was exhausted",
    "usage could not be verified",
    "ai response format was invalid",
    "exceeded the configured limit",
)


def _determine_summary_generation_method(summary: TailoredSummary) -> SectionGenerationMethod:
    explanation = summary.change_explanation.lower()
    if " via ai" in explanation:
        return "ai_assisted"
    if summary.status == "insufficient_evidence":
        return "not_applicable"
    if "deterministic fallback" in explanation or "ai summary unavailable" in explanation:
        return "deterministic_fallback"
    return "deterministic"


def _determine_experience_generation_method(
    exp_entries: list[TailoredExperienceEntry],
) -> tuple[SectionGenerationMethod, bool]:
    bullets = [bullet for entry in exp_entries for bullet in entry.bullets]
    if not bullets:
        return "not_applicable", False

    ai_count = sum(1 for b in bullets if " via ai" in b.change_explanation.lower())
    has_fallback = any(
        any(marker in b.change_explanation.lower() for marker in _FALLBACK_BULLET_MARKERS)
        for b in bullets
    )
    if ai_count > 0:
        return "ai_assisted", has_fallback
    if has_fallback:
        return "deterministic_fallback", True
    return "deterministic", False


def _build_generation_metadata_and_disclaimer(
    summary: TailoredSummary,
    exp_entries: list[TailoredExperienceEntry],
) -> tuple[TailoringGenerationMetadata, str]:
    summary_method = _determine_summary_generation_method(summary)
    exp_method, has_partial_exp_fallback = _determine_experience_generation_method(exp_entries)

    summary_used_ai = summary_method == "ai_assisted"
    exp_used_ai = exp_method == "ai_assisted"

    mode: GenerationMode
    if not summary_used_ai and not exp_used_ai:
        mode = "deterministic"
    elif (
        (summary_used_ai and exp_used_ai and not has_partial_exp_fallback)
        or (summary_used_ai and exp_method == "not_applicable")
        or (summary_method == "not_applicable" and exp_used_ai and not has_partial_exp_fallback)
    ):
        mode = "ai_assisted"
    else:
        mode = "mixed"

    if mode == "deterministic":
        if summary_method == "deterministic_fallback" or exp_method == "deterministic_fallback":
            disclaimer = (
                "AI generation fell back to deterministic processing (no AI-generated edits were accepted). "
                "All sections were produced deterministically from verified resume evidence without adding "
                "missing job description skills or inventing metrics. User review is required before treating "
                "this content as final."
            )
        else:
            disclaimer = _TAILORING_DISCLAIMER
    elif mode == "ai_assisted":
        if summary_used_ai and exp_used_ai:
            ai_scope = "the Professional Summary and Experience bullets"
        elif summary_used_ai:
            ai_scope = "the Professional Summary"
        else:
            ai_scope = "Experience bullets"
        disclaimer = (
            f"This tailored draft used AI-assisted generation for {ai_scope}, combined with "
            "deterministic processing for skills, projects, education, and certifications from "
            "verified resume evidence without adding missing job description skills or inventing "
            "metrics. User review is required before treating this content as final."
        )
    else:
        if summary_used_ai and exp_used_ai and has_partial_exp_fallback:
            mixed_detail = (
                "the Professional Summary and accepted Experience bullets were generated with AI assistance, "
                "while unaccepted Experience bullets used deterministic fallback, alongside deterministic "
                "processing for skills, projects, education, and certifications"
            )
        elif not summary_used_ai and exp_used_ai and has_partial_exp_fallback:
            mixed_detail = (
                "accepted Experience bullets were generated with AI assistance, while unaccepted "
                "Experience bullets used deterministic fallback and the Professional Summary, skills, "
                "projects, education, and certifications were processed deterministically"
            )
        elif summary_used_ai:
            exp_note = (
                "Experience bullets used deterministic fallback, alongside deterministic processing for "
                "skills, projects, education, and certifications"
                if exp_method == "deterministic_fallback"
                else "Experience bullets and all other sections (skills, projects, education, and certifications) were processed deterministically"
            )
            mixed_detail = (
                f"the Professional Summary was generated with AI assistance, while {exp_note}"
            )
        else:
            sum_note = (
                "the Professional Summary used deterministic fallback, alongside deterministic processing for "
                "skills, projects, education, and certifications"
                if summary_method == "deterministic_fallback"
                else "the Professional Summary and all other sections (skills, projects, education, and certifications) were processed deterministically"
            )
            mixed_detail = (
                f"Experience bullets were generated with AI assistance, while {sum_note}"
            )
        disclaimer = (
            f"This tailored draft used mixed generation: {mixed_detail} from verified resume evidence "
            "without adding missing job description skills or inventing metrics. User review is required "
            "before treating this content as final."
        )

    metadata = TailoringGenerationMetadata(
        mode=mode,
        summary=summary_method,
        experience_bullets=exp_method,
        deterministic_sections=list(_DETERMINISTIC_SECTIONS),
    )
    return metadata, disclaimer


def _find_section(
    resume_analysis: ResumeAnalysisData,
    section_names: tuple[str, ...],
) -> DetectedSection | None:
    by_name = {sec.section_name: sec for sec in resume_analysis.detected_sections}
    for name in section_names:
        if name in by_name:
            return by_name[name]
    return None


def _jd_skill_lookup(
    job_description_analysis: JobDescriptionAnalysisData,
) -> dict[str, str]:
    lookup: dict[str, str] = {}
    for skill in job_description_analysis.required_technical_skills:
        lookup[skill.name.lower()] = "required"
    for skill in job_description_analysis.required_soft_skills:
        lookup[skill.name.lower()] = "required"
    for skill in job_description_analysis.preferred_technical_skills:
        lookup.setdefault(skill.name.lower(), "preferred")
    for skill in job_description_analysis.preferred_soft_skills:
        lookup.setdefault(skill.name.lower(), "preferred")
    return lookup


def _matched_jd_skills_in_text(text: str, jd_lookup: dict[str, str]) -> list[str]:
    tech_defs, soft_defs = match_skills_in_text(text)
    required_matches: list[str] = []
    preferred_matches: list[str] = []
    for defn in (*tech_defs, *soft_defs):
        level = jd_lookup.get(defn.name.lower())
        if level == "required" and defn.name not in required_matches:
            required_matches.append(defn.name)
        elif level == "preferred" and defn.name not in preferred_matches and defn.name not in required_matches:
            preferred_matches.append(defn.name)
    return [*required_matches, *preferred_matches]


def _jd_relevance_score(
    matched_skill_names: list[str],
    jd_lookup: dict[str, str],
) -> tuple[int, int, int]:
    """Weight required JD skill matches (2x) above preferred matches (1x)."""
    required_count = sum(
        1 for name in matched_skill_names if jd_lookup.get(name.lower()) == "required"
    )
    preferred_count = len(matched_skill_names) - required_count
    return (required_count * 2 + preferred_count, required_count, len(matched_skill_names))


def _rewrite_bullet_safely(raw_bullet: str) -> tuple[str, bool, str]:
    """Improve passive bullet openings conservatively while preserving all facts."""
    cleaned = _WHITESPACE_RE.sub(" ", raw_bullet.strip())
    if not cleaned:
        return cleaned, False, "Retained empty text."

    resp_match = _RESPONSIBLE_GERUND_RE.match(cleaned)
    if resp_match:
        verb_word = resp_match.group(1).lower()
        remainder = resp_match.group(2).strip()
        past_verb = _GERUND_TO_PAST.get(verb_word)
        if past_verb and remainder:
            rewritten = f"{past_verb} {remainder}"
            return (
                rewritten,
                True,
                "Replaced passive opening with direct action verb while preserving original facts.",
            )
        if remainder:
            rewritten = f"Managed {verb_word} {remainder}"
            return (
                rewritten,
                True,
                "Replaced passive opening with action-oriented phrasing while preserving original facts.",
            )

    assisted_match = _ASSISTED_RE.match(cleaned)
    if assisted_match:
        remainder = assisted_match.group(1).strip()
        if remainder:
            rewritten = f"Contributed to {remainder}"
            return (
                rewritten,
                True,
                "Clarified collaborative phrasing while preserving original level of ownership.",
            )

    handled_match = _HANDLED_RE.match(cleaned)
    if handled_match:
        remainder = handled_match.group(1).strip()
        if remainder:
            rewritten = f"Managed {remainder}"
            return (
                rewritten,
                True,
                "Replaced 'Handled' with clearer action phrasing while preserving original facts.",
            )

    return cleaned, False, "Retained original wording; already direct and factual."


def _tailor_skills(
    resume_analysis: ResumeAnalysisData,
    matching_result: ResumeMatchData,
    jd_lookup: dict[str, str],
) -> TailoredSkillsSection:
    """Prioritize existing resume skills matching the JD; never add missing skills."""
    all_existing = [*resume_analysis.technical_skills, *resume_analysis.soft_skills]
    if not all_existing:
        return TailoredSkillsSection(
            prioritized_technical_skills=[],
            prioritized_soft_skills=[],
            excluded_missing_jd_skills=[m.name for m in matching_result.missing_skills],
            status="insufficient_evidence",
            source_sections=[],
            change_explanation=(
                "No skills were extracted from the resume; missing JD skills were "
                "excluded and not fabricated."
            ),
            requires_user_review=True,
        )

    def prioritize_group(skills: list[ExtractedSkill]) -> tuple[list[TailoredSkillItem], bool]:
        matched_req: list[TailoredSkillItem] = []
        matched_pref: list[TailoredSkillItem] = []
        other: list[TailoredSkillItem] = []

        for skill in skills:
            req_level = jd_lookup.get(skill.name.lower())
            item = TailoredSkillItem(
                name=skill.name,
                category=skill.category,
                is_jd_match=req_level is not None,
                requirement_level=req_level,  # type: ignore[arg-type]
                source_sections=list(skill.source_sections),
            )
            if req_level == "required":
                matched_req.append(item)
            elif req_level == "preferred":
                matched_pref.append(item)
            else:
                other.append(item)

        ordered = [*matched_req, *matched_pref, *other]
        reordered = [o.name for o in ordered] != [s.name for s in skills]
        return ordered, reordered

    tech_items, tech_reordered = prioritize_group(resume_analysis.technical_skills)
    soft_items, soft_reordered = prioritize_group(resume_analysis.soft_skills)

    sources: list[str] = []
    for skill in all_existing:
        for src in skill.source_sections:
            if src not in sources:
                sources.append(src)

    reordered = tech_reordered or soft_reordered or any(
        item.is_jd_match for item in (*tech_items, *soft_items)
    )
    status: TailoringStatus = "rewritten" if (tech_reordered or soft_reordered) else "retained"
    explanation = (
        "Prioritized existing resume skills that match job requirements while keeping "
        "missing JD skills excluded."
        if reordered
        else "Retained existing resume skills; no reordering needed and no missing skills added."
    )

    return TailoredSkillsSection(
        prioritized_technical_skills=tech_items,
        prioritized_soft_skills=soft_items,
        excluded_missing_jd_skills=[m.name for m in matching_result.missing_skills],
        status=status,
        source_sections=sources,
        change_explanation=explanation,
        requires_user_review=True,
    )


def _looks_like_experience_prose(line: str) -> bool:
    """Detect non-bulleted description sentences so they are not stuffed into job headers."""
    if len(line) > 100:
        return True
    if line.endswith((".", "!", "?")) and len(line.split()) >= 6:
        lower = line.lower()
        if not lower.endswith(("inc.", "ltd.", "corp.", "llc.", "co.")):
            return True
    return False


def _tailor_experience(
    resume_analysis: ResumeAnalysisData,
    jd_lookup: dict[str, str],
) -> tuple[TailoringStatus, list[TailoredExperienceEntry]]:
    """Clarify and prioritize work/internship experience bullets while preserving facts."""
    exp_sections = [
        sec
        for sec in resume_analysis.detected_sections
        if sec.section_name in {"work_experience", "internships"}
    ]
    if not exp_sections:
        return "insufficient_evidence", []

    entries: list[TailoredExperienceEntry] = []
    any_rewritten = False

    for sec in exp_sections:
        current_header: str | None = None
        current_bullets: list[TailoredBullet] = []

        def flush_entry() -> None:
            if current_header is None and not current_bullets:
                return
            entry_text = "\n".join(
                [current_header or "", *(b.tailored_text for b in current_bullets)]
            )
            entry_matched = _matched_jd_skills_in_text(entry_text, jd_lookup)
            # Sort bullets within each role by weighted required/preferred JD alignment.
            sorted_bullets = sorted(
                current_bullets,
                key=lambda b: _jd_relevance_score(b.matched_jd_skills, jd_lookup),
                reverse=True,
            )
            entries.append(
                TailoredExperienceEntry(
                    header=current_header,
                    source_section=sec.section_name,
                    matched_jd_skills=entry_matched,
                    bullets=sorted_bullets,
                    requires_user_review=True,
                )
            )

        def append_bullet_text(raw_body: str) -> None:
            nonlocal any_rewritten
            rewritten, was_changed, explanation = _rewrite_bullet_safely(raw_body)
            if was_changed:
                any_rewritten = True
            matched_skills = _matched_jd_skills_in_text(raw_body, jd_lookup)
            current_bullets.append(
                TailoredBullet(
                    original_text=raw_body,
                    tailored_text=rewritten,
                    status="rewritten" if was_changed else "retained",
                    source_section=sec.section_name,
                    matched_jd_skills=matched_skills,
                    change_explanation=explanation,
                    requires_user_review=True,
                )
            )

        for raw_line in sec.content.splitlines():
            stripped = raw_line.strip()
            if not stripped:
                continue

            bullet_body = extract_bullet_body(stripped)
            if bullet_body is not None:
                append_bullet_text(bullet_body)
            elif current_header is not None and _looks_like_experience_prose(stripped):
                append_bullet_text(stripped)
            elif current_bullets:
                flush_entry()
                current_bullets = []
                current_header = stripped
            else:
                current_header = merge_pipe_segment(current_header, stripped)

        flush_entry()

    if not entries:
        return "insufficient_evidence", []

    # Prioritize experience entries with higher weighted JD skill alignment, preserving ties.
    entries.sort(
        key=lambda e: _jd_relevance_score(e.matched_jd_skills, jd_lookup),
        reverse=True,
    )
    return ("rewritten" if any_rewritten else "retained"), entries


def _tailor_projects(
    resume_analysis: ResumeAnalysisData,
    jd_lookup: dict[str, str],
) -> tuple[TailoringStatus, list[TailoredProjectItem]]:
    """Prioritize projects by JD relevance and clarify descriptions without changing facts."""
    proj_sec = _find_section(resume_analysis, ("projects",))
    if proj_sec is None or not proj_sec.content.strip():
        return "insufficient_evidence", []

    blocks: list[list[str]] = []
    current_block: list[str] = []

    for raw_line in proj_sec.content.splitlines():
        stripped = raw_line.strip()
        if not stripped:
            if current_block:
                blocks.append(current_block)
                current_block = []
            continue

        is_bullet = is_bullet_line(stripped)
        if not is_bullet and current_block and any(is_bullet_line(l) for l in current_block):
            blocks.append(current_block)
            current_block = [stripped]
        else:
            current_block.append(stripped)

    if current_block:
        blocks.append(current_block)

    items: list[TailoredProjectItem] = []
    any_rewritten = False

    for block in blocks:
        first_line = block[0]
        first_is_bullet = is_bullet_line(first_line)
        if first_is_bullet:
            title = "Project"
            desc_lines = block
        else:
            title = first_line
            desc_lines = block[1:] if len(block) > 1 else [first_line]

        original_block_text = "\n".join(block)
        tailored_lines: list[str] = [] if first_is_bullet else [title]
        block_changed = False

        target_lines = desc_lines if len(block) > 1 or first_is_bullet else []
        for line in target_lines:
            b_body = extract_bullet_body(line)
            if b_body is not None:
                rewritten, changed, _ = _rewrite_bullet_safely(b_body)
                if changed:
                    block_changed = True
                tailored_lines.append(f"• {rewritten}")
            else:
                rewritten, changed, _ = _rewrite_bullet_safely(line)
                if changed:
                    block_changed = True
                tailored_lines.append(rewritten)

        if block_changed:
            any_rewritten = True

        tailored_text = "\n".join(tailored_lines)
        tech_defs, _ = match_skills_in_text(original_block_text)
        technologies = [t.name for t in tech_defs]
        matched_jd = _matched_jd_skills_in_text(original_block_text, jd_lookup)

        items.append(
            TailoredProjectItem(
                project_title=title,
                original_text=original_block_text,
                tailored_text=tailored_text,
                technologies_mentioned=technologies,
                matched_jd_skills=matched_jd,
                status="rewritten" if block_changed else "retained",
                source_section="projects",
                change_explanation=(
                    "Clarified project bullet phrasing while preserving project name and actual technologies."
                    if block_changed
                    else "Retained original project description and verified technologies."
                ),
                requires_user_review=True,
            )
        )

    if not items:
        return "insufficient_evidence", []

    items.sort(
        key=lambda p: _jd_relevance_score(p.matched_jd_skills, jd_lookup),
        reverse=True,
    )
    return ("rewritten" if any_rewritten else "retained"), items


def _preserve_factual_section(
    resume_analysis: ResumeAnalysisData,
    section_name: str,
    label: str,
) -> PreservedSectionItem:
    sec = _find_section(resume_analysis, (section_name,))
    if sec is None or not sec.content.strip():
        return PreservedSectionItem(
            section_name=section_name,
            original_content=None,
            tailored_content=None,
            status="insufficient_evidence",
            source_section=None,
            change_explanation=f"No {label.lower()} section detected in the resume; nothing inferred.",
            requires_user_review=True,
        )

    return PreservedSectionItem(
        section_name=section_name,
        original_content=sec.content,
        tailored_content=sec.content,
        status="retained",
        source_section=sec.section_name,
        change_explanation=f"Preserved original {label.lower()} details verbatim without inference.",
        requires_user_review=True,
    )


def tailor_resume(
    resume_analysis: ResumeAnalysisData,
    job_description_analysis: JobDescriptionAnalysisData,
    matching_result: ResumeMatchData,
    extracted_text: str | None = None,
    *,
    ai_provider: AIProvider | None = None,
    db: Session | object | None = UNSET_DB,
    execution_state: TailoringExecutionState | None = None,
) -> TailoredResumeData:
    """Create a fact-preserving tailored resume draft for a target JD."""
    _ = extracted_text  # Reserved for consistent signature across orchestration layers.
    jd_lookup = _jd_skill_lookup(job_description_analysis)

    summary = generate_professional_summary(
        resume_analysis=resume_analysis,
        job_description_analysis=job_description_analysis,
        matching_result=matching_result,
        ai_provider=ai_provider,
        db=db,
        execution_state=execution_state,
    )
    skills = _tailor_skills(resume_analysis, matching_result, jd_lookup)
    det_exp_status, det_exp_entries = _tailor_experience(resume_analysis, jd_lookup)
    if det_exp_entries:
        exp_status, exp_entries = improve_experience_entries(
            det_exp_entries,
            job_description_analysis=job_description_analysis,
            matching_result=matching_result,
            ai_provider=ai_provider,
            db=db,
            execution_state=execution_state,
        )
    else:
        exp_status, exp_entries = det_exp_status, det_exp_entries
    proj_status, projects = _tailor_projects(resume_analysis, jd_lookup)
    education = _preserve_factual_section(resume_analysis, "education", "Education")
    certifications = _preserve_factual_section(
        resume_analysis, "certifications", "Certifications"
    )

    missing_skill_names = [m.name for m in matching_result.missing_skills]
    unverified_requirements = [
        q.requirement_text
        for q in matching_result.qualification_comparisons
        if q.status == "not_verified"
    ]

    total_exp_bullets = sum(len(entry.bullets) for entry in exp_entries)
    bullet_explanations = [
        bullet.change_explanation for entry in exp_entries for bullet in entry.bullets
    ]
    if any("exceeded the configured limit of" in exp for exp in bullet_explanations):
        exp_explanation = (
            f"Experience ({exp_status}): Processed {len(exp_entries)} experience block(s) "
            f"({total_exp_bullets} bullet(s)) cleanly; AI bullet improvement was skipped because "
            "the bullet limit was exceeded and deterministic fallback was applied."
        )
    elif any("exceeded the supported input size" in exp for exp in bullet_explanations):
        exp_explanation = (
            f"Experience ({exp_status}): Processed {len(exp_entries)} experience block(s) "
            f"({total_exp_bullets} bullet(s)); AI improvement was skipped because the request "
            "exceeded the supported input size and original bullets were preserved."
        )
    elif any("daily budget was exhausted" in exp for exp in bullet_explanations):
        exp_explanation = (
            f"Experience ({exp_status}): Processed {len(exp_entries)} experience block(s) "
            f"({total_exp_bullets} bullet(s)); AI generation was skipped because the daily "
            "budget was exhausted and deterministic fallback was applied."
        )
    elif any("usage could not be verified" in exp for exp in bullet_explanations):
        exp_explanation = (
            f"Experience ({exp_status}): Processed {len(exp_entries)} experience block(s) "
            f"({total_exp_bullets} bullet(s)); AI generation was unavailable because usage "
            "could not be verified and deterministic fallback was applied."
        )
    else:
        exp_explanation = (
            f"Experience ({exp_status}): Processed {len(exp_entries)} experience block(s) "
            "with fact preservation."
        )

    change_explanations: list[str] = [
        f"Summary ({summary.status}): {summary.change_explanation}",
        f"Skills ({skills.status}): {skills.change_explanation}",
        exp_explanation,
        f"Projects ({proj_status}): Prioritized {len(projects)} project(s) by job relevance.",
        f"Education ({education.status}): {education.change_explanation}",
        f"Certifications ({certifications.status}): {certifications.change_explanation}",
    ]
    if missing_skill_names:
        change_explanations.append(
            "Missing JD skills excluded (not added to resume): "
            + ", ".join(missing_skill_names)
            + "."
        )
    if unverified_requirements:
        change_explanations.append(
            "Unverified JD requirements (not inferred): "
            + "; ".join(unverified_requirements[:5])
            + "."
        )

    source_evidence_sections: list[str] = []
    for sec_list in (
        summary.source_sections,
        skills.source_sections,
        [e.source_section for e in exp_entries],
        [p.source_section for p in projects],
        [education.source_section] if education.source_section else [],
        [certifications.source_section] if certifications.source_section else [],
    ):
        for sec_name in sec_list:
            if sec_name and sec_name not in source_evidence_sections:
                source_evidence_sections.append(sec_name)

    generation_metadata, disclaimer = _build_generation_metadata_and_disclaimer(
        summary, exp_entries
    )

    return TailoredResumeData(
        resume_id=resume_analysis.resume_id,
        filename=resume_analysis.filename,
        review_required=True,
        review_status="pending_user_review",
        summary=summary,
        skills=skills,
        experience_status=exp_status,
        experience_entries=exp_entries,
        projects_status=proj_status,
        projects=projects,
        education=education,
        certifications=certifications,
        change_explanations=change_explanations,
        source_evidence_sections=source_evidence_sections,
        generation_metadata=generation_metadata,
        disclaimer=disclaimer,
    )
