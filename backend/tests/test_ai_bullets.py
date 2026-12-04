import json
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
from pydantic import SecretStr
import pymupdf
import pytest

from app.ai import (
    AIGenerationRequest,
    AIGenerationResult,
    AIProvider,
    AIServiceError,
    AITimeoutError,
    DisabledAIProvider,
    GeminiProvider,
)
from app.api.v1.endpoints.resumes import get_upload_dir
from app.core.config import settings
from app.job_description.parser import analyze_job_description
from app.main import app
from app.matching.matcher import match_resume_to_job
from app.resume.analyzer import analyze_resume
from app.resume.registry import resume_registry
from app.tailoring.bullet_improver import (
    improve_experience_entries,
    validate_improved_bullet,
)
from app.tailoring.engine import tailor_resume
from app.tailoring.schemas import TailoredBullet, TailoredExperienceEntry

pytestmark = pytest.mark.usefixtures("isolated_usage_db")


class _StubBulletProvider(AIProvider):
    """Stub AI provider returning preset text or raising an AI error without live calls."""

    def __init__(self, outcome: str | Exception) -> None:
        self._outcome = outcome
        self.requests: list[AIGenerationRequest] = []

    @property
    def provider_name(self) -> str:
        return "gemini"

    def is_configured(self) -> bool:
        return True

    def validate_configuration(self) -> None:
        return None

    def generate_text(self, request: AIGenerationRequest) -> AIGenerationResult:
        self.requests.append(request)
        if isinstance(self._outcome, Exception):
            raise self._outcome
        return AIGenerationResult(
            text=self._outcome,
            provider="gemini",
            model="gemini-2.5-flash",
            input_tokens=60,
            output_tokens=40,
        )


def _sample_entries() -> list[TailoredExperienceEntry]:
    return [
        TailoredExperienceEntry(
            header="Acme Corp | Backend Developer (2022 - 2025)",
            source_section="work_experience",
            matched_jd_skills=["Python", "PostgreSQL"],
            bullets=[
                TailoredBullet(
                    original_text="Responsible for building Python APIs for internal reporting",
                    tailored_text="Built Python APIs for internal reporting",
                    status="rewritten",
                    source_section="work_experience",
                    matched_jd_skills=["Python"],
                    change_explanation="Deterministic phrasing update.",
                    requires_user_review=True,
                ),
                TailoredBullet(
                    original_text="Worked on fixing bug in PostgreSQL query layer",
                    tailored_text="Contributed to fixing bug in PostgreSQL query layer",
                    status="rewritten",
                    source_section="work_experience",
                    matched_jd_skills=["PostgreSQL"],
                    change_explanation="Deterministic phrasing update.",
                    requires_user_review=True,
                ),
            ],
            requires_user_review=True,
        )
    ]


def _analyze_match(resume_text: str, jd_text: str):
    resume = analyze_resume("bullet-id", resume_text, "resume.pdf", page_count=1)
    jd = analyze_job_description(jd_text)
    match_res = match_resume_to_job(resume, jd)
    return resume, jd, match_res


def _build_pdf(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def test_ai_bullet_improvement_valid_grammar_and_multiple_bullets() -> None:
    """Verify multiple bullets improve grammar and action phrasing cleanly with review required."""
    resume_text = (
        "Work Experience\n"
        "Acme Corp\n"
        "Backend Developer (2022 - 2025)\n"
        "• Responsible for building Python APIs for internal reporting\n"
        "• Worked on fixing bug in PostgreSQL query layer\n\n"
        "Internships\n"
        "Beta Labs\n"
        "Software Intern\n"
        "• Helped with writing FastAPI test endpoints"
    )
    jd_text = "Required Skills: Python, FastAPI, PostgreSQL, Docker"
    resume, jd, match_res = _analyze_match(resume_text, jd_text)

    ai_json = json.dumps(
        {
            "bullets": [
                {
                    "id": "0",
                    "improved_text": "Developed Python APIs to support internal reporting workflows.",
                },
                {
                    "id": "1",
                    "improved_text": "Resolved bugs in the PostgreSQL query layer.",
                },
                {
                    "id": "2",
                    "improved_text": "Contributed to writing FastAPI test endpoints.",
                },
            ]
        }
    )
    stub = _StubBulletProvider(ai_json)
    tailored = tailor_resume(resume, jd, match_res, ai_provider=stub)

    assert len(stub.requests) == 2  # 1 summary call + 1 batched bullet call
    assert tailored.experience_status == "rewritten"
    assert len(tailored.experience_entries) == 2

    all_bullets = [b for entry in tailored.experience_entries for b in entry.bullets]
    texts = {b.original_text: b for b in all_bullets}

    assert (
        texts["Responsible for building Python APIs for internal reporting"].tailored_text
        == "Developed Python APIs to support internal reporting workflows."
    )
    assert texts["Worked on fixing bug in PostgreSQL query layer"].tailored_text == (
        "Resolved bugs in the PostgreSQL query layer."
    )
    assert texts["Helped with writing FastAPI test endpoints"].tailored_text == (
        "Contributed to writing FastAPI test endpoints."
    )
    assert all(b.status == "rewritten" and b.requires_user_review is True for b in all_bullets)


@pytest.mark.parametrize(
    "fabricated_bullet",
    [
        "Developed Python APIs for internal reporting, cutting latency by 45%.",
        "Developed Python and Docker APIs for internal reporting.",
        "Developed Python APIs for internal reporting for a team of 8 engineers.",
        "Senior Principal Engineer who developed Python APIs for internal reporting.",
        "Led a cross-functional initiative building Python APIs for internal reporting.",
        "Developed Python APIs for internal reporting, earning a top-performing employee award.",
        "Developed Python APIs across microservices, CI/CD pipelines, cloud deployments, and distributed caching layers.",
    ],
)
def test_ai_bullet_validation_rejects_fabricated_claims(fabricated_bullet: str) -> None:
    """Verify unsupported metrics, tools, team scale, titles, ownership, and achievements fail."""
    resume_text = (
        "Work Experience\n"
        "Acme Corp | Backend Developer\n"
        "• Responsible for building Python APIs for internal reporting"
    )
    jd_text = "Required Skills: Python, Docker, Kubernetes"
    _resume, jd, match_res = _analyze_match(resume_text, jd_text)

    is_valid, reason = validate_improved_bullet(
        fabricated_bullet,
        original_bullet="Responsible for building Python APIs for internal reporting",
        entry_header="Acme Corp | Backend Developer",
        matching_result=match_res,
    )
    assert is_valid is False
    assert reason is not None

    entries = _sample_entries()
    ai_json = json.dumps(
        {
            "bullets": [
                {"id": "0", "improved_text": fabricated_bullet},
                {"id": "1", "improved_text": "Resolved bugs in the PostgreSQL query layer."},
            ]
        }
    )
    status_val, improved = improve_experience_entries(
        entries,
        job_description_analysis=jd,
        matching_result=match_res,
        ai_provider=_StubBulletProvider(ai_json),
    )

    # First bullet rejected -> original text preserved verbatim; second bullet accepted.
    assert status_val == "rewritten"
    b0, b1 = improved[0].bullets
    assert b0.tailored_text == "Responsible for building Python APIs for internal reporting"
    assert b0.status == "retained"
    assert b1.tailored_text == "Resolved bugs in the PostgreSQL query layer."
    assert b1.status == "rewritten"


def test_ai_bullet_missing_api_key_preserves_original_bullets() -> None:
    """Verify unconfigured Gemini (missing API key) preserves original bullets safely."""
    jd = analyze_job_description("Required Skills: Python, PostgreSQL")
    resume = analyze_resume("id", "Technical Skills\nPython, PostgreSQL", "r.pdf", 1)
    match_res = match_resume_to_job(resume, jd)

    unconfigured = GeminiProvider(api_key=None, model="gemini-2.5-flash", timeout_seconds=15.0)
    status_val, updated = improve_experience_entries(
        _sample_entries(),
        job_description_analysis=jd,
        matching_result=match_res,
        ai_provider=unconfigured,
    )

    assert status_val == "retained"
    for bullet in updated[0].bullets:
        assert bullet.tailored_text == bullet.original_text
        assert bullet.status == "retained"
        assert bullet.requires_user_review is True


@pytest.mark.parametrize(
    "failure_outcome",
    [
        AITimeoutError(provider="gemini"),
        AIServiceError("Empty response", provider="gemini"),
        "   ",
        "not valid json at all",
    ],
)
def test_ai_bullet_timeout_and_empty_responses_preserve_originals(
    failure_outcome: str | Exception,
) -> None:
    """Verify timeouts, empty payloads, and bad JSON fall back to original bullets cleanly."""
    jd = analyze_job_description("Required Skills: Python, PostgreSQL")
    resume = analyze_resume("id", "Technical Skills\nPython, PostgreSQL", "r.pdf", 1)
    match_res = match_resume_to_job(resume, jd)

    status_val, updated = improve_experience_entries(
        _sample_entries(),
        job_description_analysis=jd,
        matching_result=match_res,
        ai_provider=_StubBulletProvider(failure_outcome),
    )

    assert status_val == "retained"
    for bullet in updated[0].bullets:
        assert bullet.tailored_text == bullet.original_text
        assert bullet.status == "retained"
        assert bullet.requires_user_review is True


def test_disabled_provider_preserves_deterministic_bullet_rewriting() -> None:
    """Verify AI_PROVIDER=none keeps deterministic bullet rewrites unchanged."""
    resume_text = (
        "Work Experience\n"
        "Acme Corp | Backend Developer\n"
        "• Responsible for building Python APIs for internal reporting"
    )
    jd_text = "Required Skills: Python"
    resume, jd, match_res = _analyze_match(resume_text, jd_text)

    tailored = tailor_resume(resume, jd, match_res, ai_provider=DisabledAIProvider())
    assert tailored.experience_status == "rewritten"
    assert (
        tailored.experience_entries[0].bullets[0].tailored_text
        == "Built Python APIs for internal reporting"
    )


def test_tailor_endpoint_applies_ai_experience_bullets_safely(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify POST /api/v1/resumes/{id}/tailor returns AI-improved bullets with review flags."""
    responses = iter(
        [
            "Software developer experienced in building Python APIs.",
            json.dumps(
                {
                    "bullets": [
                        {
                            "id": "0",
                            "improved_text": "Engineered Python REST APIs for internal reporting.",
                        }
                    ]
                }
            ),
        ]
    )

    class _FakeModels:
        def generate_content(self, **_kwargs):
            return SimpleNamespace(
                text=next(responses),
                usage_metadata=SimpleNamespace(prompt_token_count=20, candidates_token_count=10),
            )

    class _FakeClient:
        def __init__(self, **_kwargs) -> None:
            self.models = _FakeModels()

    monkeypatch.setattr("app.ai.gemini_provider.genai.Client", _FakeClient)
    monkeypatch.setattr(settings, "AI_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", SecretStr("AIzaTestRouteKey123"))

    resume_registry.clear()
    app.dependency_overrides[get_upload_dir] = lambda: tmp_path
    try:
        with TestClient(app) as client:
            pdf_bytes = _build_pdf(
                "Professional Summary\nSoftware developer.\n\n"
                "Technical Skills\nPython\n\n"
                "Work Experience\n"
                "Acme Corp — Developer (2022 - 2025)\n"
                "• Responsible for engineering Python REST APIs for internal reporting"
            )
            up_resp = client.post(
                "/api/v1/resumes/upload",
                files={"file": ("exp_candidate.pdf", pdf_bytes, "application/pdf")},
            )
            assert up_resp.status_code == 201
            resume_id = up_resp.json()["data"]["resume_id"]

            tailor_resp = client.post(
                f"/api/v1/resumes/{resume_id}/tailor",
                json={"job_description_text": "Required Skills: Python, Docker"},
            )
            assert tailor_resp.status_code == 200
            data = tailor_resp.json()["data"]
            assert data["review_required"] is True
            assert data["review_status"] == "pending_user_review"
            assert data["experience_status"] == "rewritten"
            bullet = data["experience_entries"][0]["bullets"][0]
            assert bullet["tailored_text"] == "Engineered Python REST APIs for internal reporting."
            assert bullet["requires_user_review"] is True
            assert "Docker" in data["skills"]["excluded_missing_jd_skills"]
    finally:
        app.dependency_overrides.clear()
        resume_registry.clear()
