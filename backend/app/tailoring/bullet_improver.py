"""AI-assisted experience bullet improvement with strict anti-fabrication safeguards."""

import json
import logging
import re

from sqlalchemy.orm import Session

from app.ai import (
    MAX_AI_PROMPT_CHARS,
    AIProvider,
    build_validated_ai_request,
    get_ai_provider,
)
from app.core.config import settings
from app.core.text_utils import clean_single_line, extract_bullet_body
from app.job_description.schemas import JobDescriptionAnalysisData
from app.matching.schemas import ResumeMatchData
from app.resume.skill_extractor import match_skills_in_text
from app.tailoring.schemas import TailoredBullet, TailoredExperienceEntry, TailoringStatus
from app.usage import UNSET_DB, TailoringExecutionState, execute_budgeted_ai_generation

logger = logging.getLogger(__name__)

_MIN_BULLET_CHARS = 8
_MAX_BULLET_CHARS = 450
_NUMBER_TOKEN_RE = re.compile(r"(?<!\w)\d+(?:[.,]\d+)*[%x+]?")
_WORD_TOKEN_RE = re.compile(r"[a-zA-Z0-9]+")
_META_CHATTER_RE = re.compile(
    r"(?:as an ai\b|i cannot\b|here is\b|improved\s*:|\[insert\b|<[^>]+>)",
    re.IGNORECASE,
)
_MONTH_OR_QUARTER_TOKENS: tuple[str, ...] = (
    "january",
    "february",
    "march",
    "april",
    "june",
    "july",
    "august",
    "september",
    "october",
    "november",
    "december",
    "q1",
    "q2",
    "q3",
    "q4",
)

_STOPWORDS: frozenset[str] = frozenset(
    {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "by",
        "for",
        "from",
        "in",
        "into",
        "is",
        "of",
        "on",
        "or",
        "that",
        "the",
        "their",
        "this",
        "to",
        "using",
        "with",
    }
)

_SCALE_AND_COUNT_TOKENS: tuple[str, ...] = (
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "dozen",
    "hundred",
    "thousand",
    "million",
    "billion",
    "team of",
    "engineers",
    "developers",
    "members",
    "direct reports",
    "users",
    "customers",
    "clients",
    "requests",
    "daily",
    "weekly",
    "monthly",
    "annually",
    "doubled",
    "tripled",
    "halved",
)

_TITLE_NOUN_TOKENS: tuple[str, ...] = (
    "senior",
    "principal",
    "staff",
    "architect",
    "director",
    "manager",
    "vp",
    "cto",
    "chief",
    "supervisor",
)

_ACHIEVEMENT_TOKENS: tuple[str, ...] = (
    "award",
    "awarded",
    "promoted",
    "recognition",
    "honored",
    "record",
    "top-performing",
    "ranked",
)

_ELEVATED_LEADERSHIP_ALLOWLIST: dict[str, tuple[str, ...]] = {
    "led": ("led", "lead", "leading"),
    "managed": ("managed", "manage", "managing", "handled"),
    "directed": ("directed", "direct", "directing"),
    "mentored": ("mentored", "mentor", "mentoring"),
    "supervised": ("supervised", "supervise", "supervising"),
    "spearheaded": ("spearheaded", "spearhead", "spearheading"),
    "architected": ("architected", "architect", "architecting"),
}

_BULLET_SYSTEM_INSTRUCTION = (
    "You refine existing resume work-experience and internship bullet points for grammar, "
    "clarity, concise action verbs, and alignment with the target job description wording. "
    "Preserve ALL original factual claims strictly. NEVER invent metrics, percentages, "
    "numbers, responsibilities, technologies, tools, job titles, dates, achievements, "
    "team sizes, or project scale. Return ONLY a valid JSON object of the form: "
    '{"bullets": [{"id": "0", "improved_text": "..."}]}.'
)


def _contains_whole_phrase(text_lower: str, phrase_lower: str) -> bool:
    if not phrase_lower:
        return False
    pattern = rf"(?<!\w){re.escape(phrase_lower)}(?!\w)"
    return bool(re.search(pattern, text_lower))


def _normalize_candidate_bullet(raw_text: str) -> str:
    stripped_quotes = raw_text.strip().strip('"\'')
    extracted = extract_bullet_body(stripped_quotes)
    candidate = extracted if extracted is not None else stripped_quotes
    return clean_single_line(candidate)


def _stem_token(token: str) -> str:
    """Normalize common English inflection suffixes for fair lexical overlap checks."""
    word = token.lower()
    if len(word) >= 6 and word.endswith("ies"):
        return f"{word[:-3]}y"
    if len(word) >= 6 and word.endswith("ing"):
        return word[:-3]
    if len(word) >= 5 and word.endswith("ed"):
        return word[:-2]
    if len(word) >= 5 and word.endswith("es"):
        return word[:-2]
    if len(word) >= 4 and word.endswith("s"):
        return word[:-1]
    return word


def _meaningful_words(text: str) -> set[str]:
    return {
        _stem_token(token)
        for token in _WORD_TOKEN_RE.findall(text)
        if len(token) >= 3 and token.lower() not in _STOPWORDS
    }


def validate_improved_bullet(
    candidate_text: str,
    *,
    original_bullet: str,
    entry_header: str | None = None,
    matching_result: ResumeMatchData | None = None,
) -> tuple[bool, str | None]:
    """Verify an AI-improved bullet preserves original facts and adds no inventions."""
    cleaned = _normalize_candidate_bullet(candidate_text)
    orig_clean = clean_single_line(original_bullet)
    if len(cleaned) < _MIN_BULLET_CHARS or len(cleaned) > _MAX_BULLET_CHARS:
        return False, "Improved bullet length fell outside safe bounds."
    if _META_CHATTER_RE.search(cleaned):
        return False, "Bullet contained AI meta-text or placeholder markup."
    if cleaned.endswith("...") and not orig_clean.endswith("..."):
        return False, "Improved bullet appears truncated."

    orig_words = orig_clean.split()
    cand_words = cleaned.split()
    if len(cand_words) > max(len(orig_words) * 2 + 6, 18):
        return False, "Improved bullet expanded excessively beyond original responsibility."

    orig_lower = orig_clean.lower()
    cand_lower = cleaned.lower()
    context_text = f"{orig_clean} {entry_header or ''}".strip()
    context_lower = context_text.lower()

    # 1. Prevent invented technologies or skills not already in this bullet/entry header.
    allowed_tech, allowed_soft = match_skills_in_text(context_text)
    allowed_skill_names = {s.name.lower() for s in (*allowed_tech, *allowed_soft)}
    cand_tech, cand_soft = match_skills_in_text(cleaned)
    for skill in (*cand_tech, *cand_soft):
        if skill.name.lower() not in allowed_skill_names:
            return False, "Bullet introduced an unverified technology or skill."

    if matching_result is not None:
        for missing in matching_result.missing_skills:
            missing_lower = missing.name.lower()
            if _contains_whole_phrase(cand_lower, missing_lower) and not _contains_whole_phrase(
                context_lower, missing_lower
            ):
                return False, "Bullet introduced a missing job description skill."

    # 2. Prevent invented numbers, metrics, percentages, dates, or scale quantities.
    orig_numbers = set(_NUMBER_TOKEN_RE.findall(orig_clean))
    for num_token in _NUMBER_TOKEN_RE.findall(cleaned):
        if num_token not in orig_numbers:
            return False, "Bullet introduced numeric metrics or dates not in the original bullet."

    for scale_token in _SCALE_AND_COUNT_TOKENS:
        if _contains_whole_phrase(cand_lower, scale_token) and not _contains_whole_phrase(
            orig_lower, scale_token
        ):
            return False, "Bullet introduced unsupported scale or team-size claims."

    for date_token in _MONTH_OR_QUARTER_TOKENS:
        if _contains_whole_phrase(cand_lower, date_token) and not _contains_whole_phrase(
            context_lower, date_token
        ):
            return False, "Bullet introduced unsupported date or timeline references."

    # 3. Prevent invented job titles, achievements, or elevated ownership verbs.
    for title_token in _TITLE_NOUN_TOKENS:
        if _contains_whole_phrase(cand_lower, title_token) and not _contains_whole_phrase(
            context_lower, title_token
        ):
            return False, "Bullet introduced an unverified job title or seniority qualifier."

    for ach_token in _ACHIEVEMENT_TOKENS:
        if _contains_whole_phrase(cand_lower, ach_token) and not _contains_whole_phrase(
            orig_lower, ach_token
        ):
            return False, "Bullet introduced an unverified achievement claim."

    for elevated_verb, allowed_roots in _ELEVATED_LEADERSHIP_ALLOWLIST.items():
        if _contains_whole_phrase(cand_lower, elevated_verb):
            if not any(_contains_whole_phrase(orig_lower, root) for root in allowed_roots):
                return False, "Bullet elevated ownership beyond original responsibility."

    # 4. Require core lexical grounding against the original bullet.
    orig_terms = _meaningful_words(orig_clean)
    cand_terms = _meaningful_words(cleaned)
    if orig_terms:
        overlap = orig_terms & cand_terms
        if not overlap or (len(orig_terms) >= 4 and len(overlap) / len(orig_terms) < 0.3):
            return False, "Bullet drifted too far from original factual content."

    return True, None


def _append_fallback_note_to_entries(
    entries: list[TailoredExperienceEntry],
    note: str,
) -> tuple[TailoringStatus, list[TailoredExperienceEntry]]:
    """Retain deterministic bullet text while appending an audit explanation note."""
    preserved_entries: list[TailoredExperienceEntry] = []
    any_rewritten = False
    for entry in entries:
        updated_bullets: list[TailoredBullet] = []
        for bullet in entry.bullets:
            if bullet.status == "rewritten":
                any_rewritten = True
            updated_bullets.append(
                bullet.model_copy(
                    update={
                        "change_explanation": f"{bullet.change_explanation} ({note})",
                        "requires_user_review": True,
                    }
                )
            )
        preserved_entries.append(
            entry.model_copy(
                update={"bullets": updated_bullets, "requires_user_review": True}
            )
        )
    if not preserved_entries:
        return "insufficient_evidence", preserved_entries
    return ("rewritten" if any_rewritten else "retained"), preserved_entries


def _preserve_original_entries(
    entries: list[TailoredExperienceEntry],
    reason: str,
) -> tuple[TailoringStatus, list[TailoredExperienceEntry]]:
    preserved: list[TailoredExperienceEntry] = []
    for entry in entries:
        preserved_bullets = [
            bullet.model_copy(
                update={
                    "tailored_text": bullet.original_text,
                    "status": "retained",
                    "change_explanation": reason,
                    "requires_user_review": True,
                }
            )
            for bullet in entry.bullets
        ]
        preserved.append(
            entry.model_copy(
                update={
                    "bullets": preserved_bullets,
                    "requires_user_review": True,
                }
            )
        )
    status_val: TailoringStatus = "retained" if preserved else "insufficient_evidence"
    return status_val, preserved


def _parse_bullet_response_json(raw_text: str) -> dict[str, str] | None:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)

    try:
        parsed = json.loads(cleaned)
    except ValueError:
        return None

    items = parsed.get("bullets") if isinstance(parsed, dict) else parsed
    if not isinstance(items, list):
        return None

    by_id: dict[str, str] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        item_id = item.get("id")
        improved = item.get("improved_text")
        if (
            isinstance(item_id, (int, str))
            and not isinstance(item_id, bool)
            and isinstance(improved, str)
            and improved.strip()
        ):
            normalized_id = str(item_id).strip()
            if normalized_id:
                by_id[normalized_id] = improved
    return by_id


def _build_bullets_prompt(
    indexed_bullets: list[tuple[str, str | None, str, list[str]]],
    job_description_analysis: JobDescriptionAnalysisData,
) -> str:
    jd_excerpt = clean_single_line(job_description_analysis.normalized_text)[:1000]
    bullet_lines = [
        f'- id="{idx}" role="{header or "Experience"}" matched_skills="{", ".join(matched) if matched else "none"}": {orig}'
        for idx, header, orig, matched in indexed_bullets
    ]
    return "\n".join(
        [
            "Target Job Description Context (use ONLY for wording relevance, do NOT add missing skills):",
            jd_excerpt,
            "",
            "Original Experience Bullets to Refine:",
            *bullet_lines,
        ]
    )


def improve_experience_entries(
    entries: list[TailoredExperienceEntry],
    *,
    job_description_analysis: JobDescriptionAnalysisData,
    matching_result: ResumeMatchData,
    ai_provider: AIProvider | None = None,
    max_ai_bullets: int | None = None,
    db: Session | object | None = UNSET_DB,
    execution_state: TailoringExecutionState | None = None,
) -> tuple[TailoringStatus, list[TailoredExperienceEntry]]:
    """Improve experience bullets via AI when enabled, preserving original facts safely."""
    if not entries:
        return "insufficient_evidence", []

    indexed_bullets: list[tuple[str, str | None, str, list[str]]] = []
    id_lookup: dict[tuple[int, int], str] = {}
    counter = 0
    for entry_idx, entry in enumerate(entries):
        for bullet_idx, bullet in enumerate(entry.bullets):
            bullet_id = str(counter)
            indexed_bullets.append(
                (bullet_id, entry.header, bullet.original_text, bullet.matched_jd_skills)
            )
            id_lookup[(entry_idx, bullet_idx)] = bullet_id
            counter += 1

    if not indexed_bullets:
        return "retained", entries

    provider = ai_provider if ai_provider is not None else get_ai_provider()
    if provider.provider_name == "none":
        any_rewritten = any(
            bullet.status == "rewritten" for entry in entries for bullet in entry.bullets
        )
        return ("rewritten" if any_rewritten else "retained"), entries

    bullet_limit = (
        max_ai_bullets if max_ai_bullets is not None else settings.MAX_AI_BULLETS_PER_REQUEST
    )
    if len(indexed_bullets) > bullet_limit:
        logger.warning(
            "AI bullet improvement skipped because bullet count (%d) exceeded limit (%d).",
            len(indexed_bullets),
            bullet_limit,
        )
        skip_note = (
            f"AI bullet improvement skipped because bullet count ({len(indexed_bullets)}) "
            f"exceeded the configured limit of {bullet_limit}; deterministic fallback applied."
        )
        return _append_fallback_note_to_entries(entries, skip_note)

    if not provider.is_configured():
        logger.warning(
            "AI bullet improvement skipped because %s provider is not configured.",
            provider.provider_name,
        )
        if execution_state is not None:
            execution_state.provider_error = True
        return _preserve_original_entries(
            entries,
            "Preserved original bullet; AI provider credentials are not configured.",
        )

    prompt = _build_bullets_prompt(indexed_bullets, job_description_analysis)
    request = build_validated_ai_request(
        prompt=prompt,
        system_instruction=_BULLET_SYSTEM_INSTRUCTION,
        temperature=0.15,
        max_output_tokens=min(2048, 120 * len(indexed_bullets) + 128),
        response_mime_type="application/json",
    )
    if request is None:
        logger.warning(
            "AI bullet improvement skipped because prompt length (%d) exceeded limit (%d).",
            len(prompt),
            MAX_AI_PROMPT_CHARS,
        )
        if execution_state is not None:
            execution_state.input_too_large = True
        return _preserve_original_entries(
            entries,
            "Preserved original bullet; AI improvement was skipped because the request exceeded the supported input size.",
        )

    exec_outcome = execute_budgeted_ai_generation(
        provider=provider,
        request=request,
        db=db,
    )
    if exec_outcome.status == "budget_exhausted":
        if execution_state is not None:
            execution_state.budget_exhausted = True
        return _append_fallback_note_to_entries(
            entries,
            "AI generation was skipped because the daily budget was exhausted; deterministic fallback applied.",
        )
    if exec_outcome.status == "db_unavailable":
        if execution_state is not None:
            execution_state.db_unavailable = True
        return _append_fallback_note_to_entries(
            entries,
            "AI generation was unavailable because usage could not be verified; deterministic fallback applied.",
        )
    if exec_outcome.status == "provider_error" or exec_outcome.result is None:
        if execution_state is not None:
            execution_state.provider_error = True
        exc = exec_outcome.error
        logger.warning(
            "AI bullet improvement failed (%s, status=%s); preserving original bullets.",
            type(exc).__name__ if exc is not None else "UnknownError",
            exc.status_code if exc is not None else None,
        )
        return _preserve_original_entries(
            entries,
            "Preserved original bullet; AI provider was unavailable.",
        )
    result = exec_outcome.result

    improved_map = _parse_bullet_response_json(result.text)
    if improved_map is None:
        logger.warning("AI bullet improvement returned unparseable JSON; preserving originals.")
        if execution_state is not None:
            execution_state.invalid_ai_output = True
        return _preserve_original_entries(
            entries,
            "Preserved original bullet; AI response format was invalid.",
        )

    updated_entries: list[TailoredExperienceEntry] = []
    any_rewritten = False

    for entry_idx, entry in enumerate(entries):
        new_bullets: list[TailoredBullet] = []
        for bullet_idx, bullet in enumerate(entry.bullets):
            bullet_id = id_lookup[(entry_idx, bullet_idx)]
            raw_candidate = improved_map.get(bullet_id)
            if raw_candidate is None:
                if execution_state is not None:
                    execution_state.invalid_ai_output = True
                new_bullets.append(
                    bullet.model_copy(
                        update={
                            "tailored_text": bullet.original_text,
                            "status": "retained",
                            "change_explanation": "Preserved original bullet; no AI revision returned.",
                            "requires_user_review": True,
                        }
                    )
                )
                continue

            cleaned_candidate = _normalize_candidate_bullet(raw_candidate)
            is_valid, reason = validate_improved_bullet(
                cleaned_candidate,
                original_bullet=bullet.original_text,
                entry_header=entry.header,
                matching_result=matching_result,
            )
            if not is_valid:
                logger.warning("AI bullet rejected by anti-fabrication guard: %s", reason)
                if execution_state is not None:
                    execution_state.invalid_ai_output = True
                new_bullets.append(
                    bullet.model_copy(
                        update={
                            "tailored_text": bullet.original_text,
                            "status": "retained",
                            "change_explanation": (
                                "Preserved original bullet after anti-fabrication validation check."
                            ),
                            "requires_user_review": True,
                        }
                    )
                )
                continue

            orig_clean = clean_single_line(bullet.original_text)
            if cleaned_candidate == orig_clean:
                new_bullets.append(
                    bullet.model_copy(
                        update={
                            "tailored_text": bullet.original_text,
                            "status": "retained",
                            "change_explanation": "Retained original wording; already clear and factual.",
                            "requires_user_review": True,
                        }
                    )
                )
            else:
                any_rewritten = True
                new_bullets.append(
                    bullet.model_copy(
                        update={
                            "tailored_text": cleaned_candidate,
                            "status": "rewritten",
                            "change_explanation": (
                                "Improved grammar, action phrasing, and clarity via AI while "
                                "preserving original facts. Review before accepting."
                            ),
                            "requires_user_review": True,
                        }
                    )
                )

        updated_entries.append(
            entry.model_copy(
                update={
                    "bullets": new_bullets,
                    "requires_user_review": True,
                }
            )
        )

    return ("rewritten" if any_rewritten else "retained"), updated_entries
