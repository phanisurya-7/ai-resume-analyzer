"""Deterministic, fact-preserving resume content tailoring engine."""

import re

from app.job_description.schemas import JobDescriptionAnalysisData
from app.matching.schemas import ResumeMatchData
from app.resume.schemas import DetectedSection, ExtractedSkill, ResumeAnalysisData
from app.resume.skill_extractor import match_skills_in_text
from app.tailoring.schemas import (
    PreservedSectionItem,
    TailoredBullet,
    TailoredExperienceEntry,
    TailoredProjectItem,
    TailoredResumeData,
    TailoredSkillItem,
    TailoredSkillsSection,
    TailoredSummary,
    TailoringStatus,
)

_BULLET_PREFIX_RE = re.compile(r"^(?:[•●▪◦‣∙·\-*]|\d+[.)])\s+(.+)$")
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
    matched: list[str] = []
    for defn in (*tech_defs, *soft_defs):
        if defn.name.lower() in jd_lookup and defn.name not in matched:
            matched.append(defn.name)
    return matched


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


def _tailor_summary(
    resume_analysis: ResumeAnalysisData,
    matching_result: ResumeMatchData,
) -> TailoredSummary:
    """Create a job-aligned summary strictly from verified resume content."""
    existing_sec = _find_section(
        resume_analysis, ("professional_summary", "career_objective")
    )
    matched_tech = [
        m.name for m in matching_result.matched_skills if m.skill_type == "technical"
    ]
    matched_soft = [
        m.name for m in matching_result.matched_skills if m.skill_type == "soft"
    ]
    matched_combined = [*matched_tech, *matched_soft]

    if existing_sec is not None:
        original_clean = _WHITESPACE_RE.sub(" ", existing_sec.content).strip()
        sources = [existing_sec.section_name]

        unmentioned_matched = [
            name
            for name in matched_combined
            if name.lower() not in original_clean.lower()
        ]
        if unmentioned_matched:
            highlighted = ", ".join(unmentioned_matched[:6])
            for m in matching_result.matched_skills:
                if m.name in unmentioned_matched[:6]:
                    for src in m.resume_evidence_sections:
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

    # No explicit summary/objective in resume: construct only if verified skills exist.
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


def _merge_header_segment(existing: str | None, segment: str) -> str:
    """Append a header segment only when it does not duplicate existing header parts."""
    if not existing:
        return segment
    parts = [part.strip() for part in existing.split("|") if part.strip()]
    if any(part.lower() == segment.lower() for part in parts):
        return existing
    return f"{existing} | {segment}"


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
            # Sort bullets within each role by JD skill match count while keeping ties in order.
            sorted_bullets = sorted(
                current_bullets,
                key=lambda b: len(b.matched_jd_skills),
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

            bullet_match = _BULLET_PREFIX_RE.match(stripped)
            if bullet_match:
                append_bullet_text(bullet_match.group(1).strip())
            elif current_header is not None and _looks_like_experience_prose(stripped):
                append_bullet_text(stripped)
            elif current_bullets:
                flush_entry()
                current_bullets = []
                current_header = stripped
            else:
                current_header = _merge_header_segment(current_header, stripped)

        flush_entry()

    if not entries:
        return "insufficient_evidence", []

    # Prioritize experience entries with higher JD skill alignment, preserving ties.
    entries.sort(key=lambda e: len(e.matched_jd_skills), reverse=True)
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

        is_bullet = bool(_BULLET_PREFIX_RE.match(stripped))
        if not is_bullet and current_block and any(_BULLET_PREFIX_RE.match(l) for l in current_block):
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
        if _BULLET_PREFIX_RE.match(first_line):
            title = "Project"
            desc_lines = block
        else:
            title = first_line
            desc_lines = block[1:] if len(block) > 1 else [first_line]

        original_block_text = "\n".join(block)
        tailored_lines: list[str] = [] if _BULLET_PREFIX_RE.match(first_line) else [title]
        block_changed = False

        target_lines = desc_lines if len(block) > 1 or _BULLET_PREFIX_RE.match(first_line) else []
        for line in target_lines:
            b_match = _BULLET_PREFIX_RE.match(line)
            if b_match:
                rewritten, changed, _ = _rewrite_bullet_safely(b_match.group(1).strip())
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

    items.sort(key=lambda p: len(p.matched_jd_skills), reverse=True)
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
) -> TailoredResumeData:
    """Create a deterministic, fact-preserving tailored resume draft for a target JD."""
    _ = extracted_text  # Reserved for consistent signature across orchestration layers.
    jd_lookup = _jd_skill_lookup(job_description_analysis)

    summary = _tailor_summary(resume_analysis, matching_result)
    skills = _tailor_skills(resume_analysis, matching_result, jd_lookup)
    exp_status, exp_entries = _tailor_experience(resume_analysis, jd_lookup)
    proj_status, projects = _tailor_projects(resume_analysis, jd_lookup)
    education = _preserve_factual_section(resume_analysis, "education", "Education")
    certifications = _preserve_factual_section(
        resume_analysis, "certifications", "Certifications"
    )

    change_explanations: list[str] = [
        f"Summary ({summary.status}): {summary.change_explanation}",
        f"Skills ({skills.status}): {skills.change_explanation}",
        f"Experience ({exp_status}): Processed {len(exp_entries)} experience block(s) with fact preservation.",
        f"Projects ({proj_status}): Prioritized {len(projects)} project(s) by job relevance.",
        f"Education ({education.status}): {education.change_explanation}",
        f"Certifications ({certifications.status}): {certifications.change_explanation}",
    ]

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
        disclaimer=_TAILORING_DISCLAIMER,
    )
