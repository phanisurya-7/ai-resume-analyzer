import json
from types import SimpleNamespace

from pydantic import SecretStr
import pytest

from app.ai import (
    AIGenerationRequest,
    AIGenerationResult,
    AIProvider,
    AIServiceError,
    DisabledAIProvider,
    GeminiProvider,
)
from app.ats.scorer import calculate_ats_score
from app.job_description.parser import analyze_job_description
from app.matching.matcher import match_resume_to_job
from app.resume.analyzer import analyze_resume
from app.tailoring.bullet_improver import (
    improve_experience_entries,
    validate_improved_bullet,
)
from app.tailoring.engine import tailor_resume
from app.tailoring.schemas import TailoredBullet, TailoredExperienceEntry
from app.tailoring.summary_generator import (
    generate_professional_summary,
    validate_generated_summary,
)

pytestmark = pytest.mark.usefixtures("isolated_usage_db")


class _StubProvider(AIProvider):
    def __init__(self, text_or_exc: str | Exception) -> None:
        self._outcome = text_or_exc

    @property
    def provider_name(self) -> str:
        return "gemini"

    def is_configured(self) -> bool:
        return True

    def validate_configuration(self) -> None:
        return None

    def generate_text(self, request: AIGenerationRequest) -> AIGenerationResult:
        if isinstance(self._outcome, Exception):
            raise self._outcome
        return AIGenerationResult(text=self._outcome, provider="gemini", model="gemini-2.5-flash")


def _analyze_all(resume_text: str, jd_text: str):
    resume = analyze_resume("hardening-id", resume_text, "resume.pdf", page_count=1)
    jd = analyze_job_description(jd_text)
    match_res = match_resume_to_job(resume, jd)
    return resume, jd, match_res


@pytest.mark.parametrize("finish_reason", ["MAX_TOKENS", "SAFETY"])
def test_gemini_provider_rejects_truncated_or_safety_blocked_responses(
    monkeypatch: pytest.MonkeyPatch,
    finish_reason: str,
) -> None:
    """Verify truncated MAX_TOKENS or blocked SAFETY responses map to AIServiceError."""

    class _FakeModels:
        def generate_content(self, **_kwargs):
            return SimpleNamespace(
                text="Partial output before truncation",
                candidates=[SimpleNamespace(finish_reason=finish_reason)],
                usage_metadata=None,
            )

    class _FakeClient:
        def __init__(self, **_kwargs) -> None:
            self.models = _FakeModels()

    monkeypatch.setattr("app.ai.gemini_provider.genai.Client", _FakeClient)
    provider = GeminiProvider(
        api_key=SecretStr("AIzaFakeKey"),
        model="gemini-2.5-flash",
        timeout_seconds=10.0,
    )
    with pytest.raises(AIServiceError):
        provider.generate_text(AIGenerationRequest(prompt="Test"))


@pytest.mark.parametrize(
    "bad_summary",
    [
        "Software engineer skilled in Python and Kubernetes orchestration.",
        "Software engineer who improved API latency 3x and scaled to 10k users.",
        "Software engineer with a B.Sc. diploma in Data Science.",
        "Principal Architect focused on Python web services.",
        "As an AI, here is a summary: [insert candidate name] builds Python APIs.",
        "Dedicated professional collaborating across dynamic cross-functional teams worldwide.",
    ],
)
def test_hardened_summary_validation_rejects_fabrications_and_chatter(bad_summary: str) -> None:
    """Verify invented skills, 3x/10k metrics, qualifications, titles, and AI chatter fail."""
    resume, _jd, match_res = _analyze_all(
        "Professional Summary\nSoftware engineer building Python tools.\n\nTechnical Skills\nPython",
        "Required: Python, Kubernetes",
    )
    is_valid, reason = validate_generated_summary(
        bad_summary,
        resume_analysis=resume,
        matching_result=match_res,
    )
    assert is_valid is False
    assert reason is not None


def test_valid_summary_and_inflected_grammar_improvements_are_accepted() -> None:
    """Verify legitimate grammar, tense, and wording improvements pass anti-fabrication checks."""
    resume, jd, match_res = _analyze_all(
        "Professional Summary\nSoftware developer working on web apps.\n\nTechnical Skills\nPython, FastAPI",
        "Required Skills: Python, FastAPI",
    )

    valid_summary, summary_reason = validate_generated_summary(
        "Software developer focused on building Python and FastAPI web applications.",
        resume_analysis=resume,
        matching_result=match_res,
    )
    assert valid_summary is True, summary_reason

    bullet_ok, bullet_reason = validate_improved_bullet(
        "Fixed bugs within the user login workflow.",
        original_bullet="Worked on fixing bug in user login flow",
        entry_header="Acme Corp | Software Developer",
        matching_result=match_res,
    )
    assert bullet_ok is True, bullet_reason

    bullet_ok_2, bullet_reason_2 = validate_improved_bullet(
        "Created automated integration tests for Python services.",
        original_bullet="Responsible for creating automated integration test for Python service",
        entry_header="Acme Corp | Software Developer",
        matching_result=match_res,
    )
    assert bullet_ok_2 is True, bullet_reason_2


@pytest.mark.parametrize(
    "bad_bullet",
    [
        "Built Python reporting services in Q3 for finance stakeholders.",
        "Built Python reporting services in October for internal teams.",
        "Built Python reporting services for internal workflows...",
        "Improved: Built Python reporting services for internal workflows",
        "Built Python and GraphQL reporting services.",
        "Senior Engineer who built Python reporting services.",
        "Built Python reporting services increasing speed 4x.",
    ],
)
def test_hardened_bullet_validation_rejects_dates_truncation_and_fabrications(bad_bullet: str) -> None:
    """Verify invented dates/quarters, truncation, chatter, skills, titles, and 4x metrics fail."""
    _resume, _jd, match_res = _analyze_all(
        "Work Experience\nAcme Corp | Developer\n• Built Python reporting services",
        "Required: Python, GraphQL",
    )
    is_valid, reason = validate_improved_bullet(
        bad_bullet,
        original_bullet="Built Python reporting services",
        entry_header="Acme Corp | Developer",
        matching_result=match_res,
    )
    assert is_valid is False
    assert reason is not None


def test_malformed_json_bool_ids_empty_and_partial_batch_fallback() -> None:
    """Verify malformed JSON, boolean IDs, empty responses, and partial batches preserve originals."""
    resume, jd, match_res = _analyze_all(
        "Work Experience\nAcme Corp\n• Built Python services\n• Maintained SQLite backups",
        "Required: Python",
    )
    entries = [
        TailoredExperienceEntry(
            header="Acme Corp",
            source_section="work_experience",
            matched_jd_skills=["Python"],
            bullets=[
                TailoredBullet(
                    original_text="Responsible for building Python services",
                    tailored_text="Built Python services",
                    status="rewritten",
                    source_section="work_experience",
                    matched_jd_skills=["Python"],
                    change_explanation="Deterministic.",
                    requires_user_review=True,
                ),
                TailoredBullet(
                    original_text="Worked on maintaining SQLite backups",
                    tailored_text="Contributed to maintaining SQLite backups",
                    status="rewritten",
                    source_section="work_experience",
                    matched_jd_skills=[],
                    change_explanation="Deterministic.",
                    requires_user_review=True,
                ),
            ],
            requires_user_review=True,
        )
    ]

    # Case 1: Malformed JSON preserves originals verbatim.
    st_bad, out_bad = improve_experience_entries(
        entries,
        job_description_analysis=jd,
        matching_result=match_res,
        ai_provider=_StubProvider("{broken json"),
    )
    assert st_bad == "retained"
    assert [b.tailored_text for b in out_bad[0].bullets] == [
        "Responsible for building Python services",
        "Worked on maintaining SQLite backups",
    ]

    # Case 2: Boolean IDs ignored + partial batch (id="0" missing, id="1" valid).
    partial_payload = json.dumps(
        {
            "bullets": [
                {"id": True, "improved_text": "Should be ignored"},
                {"id": "1", "improved_text": "Maintained SQLite backups reliably."},
            ]
        }
    )
    st_part, out_part = improve_experience_entries(
        entries,
        job_description_analysis=jd,
        matching_result=match_res,
        ai_provider=_StubProvider(partial_payload),
    )
    assert st_part == "rewritten"
    assert out_part[0].bullets[0].tailored_text == "Responsible for building Python services"
    assert out_part[0].bullets[0].status == "retained"
    assert out_part[0].bullets[1].tailored_text == "Maintained SQLite backups reliably."
    assert out_part[0].bullets[1].status == "rewritten"

    # Case 3: Summary empty response falls back safely to deterministic factual summary.
    summary_fb = generate_professional_summary(
        resume_analysis=resume,
        job_description_analysis=jd,
        matching_result=match_res,
        ai_provider=_StubProvider(""),
    )
    assert summary_fb.requires_user_review is True
    assert summary_fb.tailored_text == "Candidate with verified background in Python."
    assert "deterministic fallback" in summary_fb.change_explanation.lower()


def test_ai_tailoring_never_alters_ats_scores_or_matching_results() -> None:
    """Verify deterministic ATS scoring and skill matching stay identical regardless of AI output."""
    resume_text = (
        "Professional Summary\nSoftware engineer.\n\n"
        "Technical Skills\nPython, FastAPI\n\n"
        "Work Experience\nAcme Corp\n• Built Python APIs\n\n"
        "Education\nB.S. Computer Science"
    )
    jd_text = "Required Skills: Python, FastAPI, Docker"
    resume, jd, match_res = _analyze_all(resume_text, jd_text)

    ats_before = calculate_ats_score(resume, jd, match_res, extracted_text=resume_text)
    det_tailor = tailor_resume(resume, jd, match_res, ai_provider=DisabledAIProvider())
    ai_tailor = tailor_resume(
        resume,
        jd,
        match_res,
        ai_provider=_StubProvider(
            json.dumps({"bullets": [{"id": "0", "improved_text": "Engineered Python APIs."}]})
        ),
    )
    ats_after = calculate_ats_score(resume, jd, match_res, extracted_text=resume_text)

    assert ats_before.model_dump() == ats_after.model_dump()
    assert det_tailor.skills.excluded_missing_jd_skills == ai_tailor.skills.excluded_missing_jd_skills
    assert det_tailor.review_required is True and ai_tailor.review_required is True
