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
    AIRateLimitError,
    AIServiceError,
    AITimeoutError,
    DisabledAIProvider,
    GeminiProvider,
)
from app.api.v1.endpoints.resumes import get_upload_dir
from app.job_description.parser import analyze_job_description
from app.main import app
from app.matching.matcher import match_resume_to_job
from app.matching.schemas import MatchedSkill
from app.resume.analyzer import analyze_resume
from app.resume.registry import resume_registry
from app.tailoring.engine import tailor_resume
from app.tailoring.summary_generator import (
    generate_professional_summary,
    validate_generated_summary,
)

pytestmark = pytest.mark.usefixtures("isolated_usage_db")


class _StubGeminiProvider(AIProvider):
    """Test stub simulating a configured Gemini provider without live network calls."""

    def __init__(self, response_text: str | Exception) -> None:
        self._response_text = response_text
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
        if isinstance(self._response_text, Exception):
            raise self._response_text
        return AIGenerationResult(
            text=self._response_text,
            provider="gemini",
            model="gemini-2.5-flash",
            input_tokens=50,
            output_tokens=25,
        )


def _analyze_inputs(resume_text: str, jd_text: str):
    resume = analyze_resume("ai-sum-id", resume_text, "candidate.pdf", page_count=1)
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


def test_ai_summary_generation_success_and_jd_relevance() -> None:
    """Verify grounded Gemini summary generation prioritizes JD-relevant verified skills."""
    resume_text = (
        "Professional Summary\n"
        "Software engineer building web services.\n\n"
        "Technical Skills\n"
        "Python, FastAPI, PostgreSQL, HTML\n\n"
        "Work Experience\n"
        "Acme Corp\n"
        "• Built REST APIs with FastAPI and PostgreSQL."
    )
    jd_text = "Backend Engineer role requiring Python, FastAPI, PostgreSQL, and Docker."
    resume, jd, match_res = _analyze_inputs(resume_text, jd_text)

    stub = _StubGeminiProvider(
        "Software engineer experienced in building Python and FastAPI web services backed by PostgreSQL."
    )
    summary = generate_professional_summary(
        resume_analysis=resume,
        job_description_analysis=jd,
        matching_result=match_res,
        ai_provider=stub,
    )

    assert len(stub.requests) == 1
    sent_prompt = stub.requests[0].prompt
    assert "Python, FastAPI, PostgreSQL" in sent_prompt
    assert "Backend Engineer role requiring Python" in sent_prompt

    assert summary.status == "rewritten"
    assert summary.tailored_text == (
        "Software engineer experienced in building Python and FastAPI web services backed by PostgreSQL."
    )
    assert summary.original_text == "Software engineer building web services."
    assert "professional_summary" in summary.source_sections
    assert summary.requires_user_review is True


def test_ai_summary_missing_api_key_falls_back_gracefully() -> None:
    """Verify unconfigured Gemini (missing API key) falls back cleanly to deterministic output."""
    resume_text = (
        "Professional Summary\n"
        "Backend developer working with web APIs.\n\n"
        "Technical Skills\n"
        "Python, FastAPI"
    )
    jd_text = "Required Skills: Python, FastAPI"
    resume, jd, match_res = _analyze_inputs(resume_text, jd_text)

    unconfigured = GeminiProvider(api_key=None, model="gemini-2.5-flash", timeout_seconds=15.0)
    summary = generate_professional_summary(
        resume_analysis=resume,
        job_description_analysis=jd,
        matching_result=match_res,
        ai_provider=unconfigured,
    )

    assert summary.status == "rewritten"
    assert summary.tailored_text is not None
    assert "Python" in summary.tailored_text
    assert "deterministic fallback" in summary.change_explanation.lower()
    assert summary.requires_user_review is True


@pytest.mark.parametrize(
    "provider_outcome",
    [
        AIServiceError("Gemini returned an empty or malformed response.", provider="gemini"),
        AITimeoutError(provider="gemini"),
        AIRateLimitError(provider="gemini", retry_after_seconds=30),
        "   ",
    ],
)
def test_ai_summary_empty_and_error_responses_fall_back_gracefully(
    provider_outcome: str | Exception,
) -> None:
    """Verify empty responses, timeouts, and rate limits degrade safely without crashing."""
    resume_text = "Technical Skills\nPython, PostgreSQL"
    jd_text = "Required Skills: Python, PostgreSQL"
    resume, jd, match_res = _analyze_inputs(resume_text, jd_text)

    stub = _StubGeminiProvider(provider_outcome)
    summary = generate_professional_summary(
        resume_analysis=resume,
        job_description_analysis=jd,
        matching_result=match_res,
        ai_provider=stub,
    )

    assert summary.status == "rewritten"
    assert summary.tailored_text == "Candidate with verified background in Python, PostgreSQL."
    assert summary.requires_user_review is True


def test_ai_summary_insufficient_evidence_skips_ai_call() -> None:
    """Verify minimal resumes without evidence never call Gemini and return insufficient_evidence."""
    resume_text = "Candidate Notes\nAvailable immediately."
    jd_text = "Required Skills: Python, FastAPI"
    resume, jd, match_res = _analyze_inputs(resume_text, jd_text)

    stub = _StubGeminiProvider("Senior Engineer with 10 years of Python experience.")
    summary = generate_professional_summary(
        resume_analysis=resume,
        job_description_analysis=jd,
        matching_result=match_res,
        ai_provider=stub,
    )

    assert stub.requests == []
    assert summary.status == "insufficient_evidence"
    assert summary.tailored_text is None
    assert summary.requires_user_review is True


@pytest.mark.parametrize(
    "fabricated_text",
    [
        "Software developer specializing in Python, FastAPI, and Docker microservices.",
        "Backend engineer with 6+ years of experience building Python APIs.",
        "Software developer who improved API throughput by 45% using Python.",
        "AWS Certified Solutions Architect experienced with Python and FastAPI.",
        "Engineer holding a Master's degree in Computer Science working with Python.",
        "Senior Principal Engineer focused on Python and FastAPI backends.",
    ],
)
def test_anti_fabrication_validation_rejects_invented_claims(fabricated_text: str) -> None:
    """Verify invented skills, years, metrics, certs, degrees, and seniority are rejected."""
    resume_text = (
        "Professional Summary\n"
        "Software developer building web tools.\n\n"
        "Technical Skills\n"
        "Python, FastAPI"
    )
    jd_text = (
        "Required: Senior Principal Engineer, 6+ years, Docker, Master's degree, "
        "AWS Certified, Python, FastAPI"
    )
    resume, jd, match_res = _analyze_inputs(resume_text, jd_text)

    is_valid, reason = validate_generated_summary(
        fabricated_text,
        resume_analysis=resume,
        matching_result=match_res,
    )
    assert is_valid is False
    assert reason is not None

    stub = _StubGeminiProvider(fabricated_text)
    summary = generate_professional_summary(
        resume_analysis=resume,
        job_description_analysis=jd,
        matching_result=match_res,
        ai_provider=stub,
    )
    assert summary.tailored_text is not None
    assert "Docker" not in summary.tailored_text
    assert "45%" not in summary.tailored_text
    assert "6+" not in summary.tailored_text
    assert "deterministic fallback" in summary.change_explanation.lower()


def test_disabled_provider_preserves_deterministic_summary() -> None:
    """Verify AI_PROVIDER=none keeps deterministic summary behavior verbatim."""
    resume_text = (
        "Professional Summary\n"
        "Software engineer.\n\n"
        "Technical Skills\n"
        "Python, FastAPI"
    )
    jd_text = "Required Skills: Python, FastAPI"
    resume, jd, match_res = _analyze_inputs(resume_text, jd_text)

    tailored = tailor_resume(
        resume_analysis=resume,
        job_description_analysis=jd,
        matching_result=match_res,
        ai_provider=DisabledAIProvider(),
    )
    assert tailored.summary.status == "rewritten"
    assert tailored.summary.tailored_text == (
        "Software engineer. Verified job-aligned capabilities include Python, FastAPI."
    )
    assert tailored.summary.requires_user_review is True
    assert tailored.review_required is True
    assert tailored.review_status == "pending_user_review"


def test_tailor_api_endpoint_integrates_gemini_summary_safely(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify POST /api/v1/resumes/{id}/tailor returns AI summary with pending_user_review."""

    class _FakeModels:
        def generate_content(self, **_kwargs):
            return SimpleNamespace(
                text="Backend software developer experienced in Python and FastAPI services.",
                usage_metadata=SimpleNamespace(prompt_token_count=30, candidates_token_count=12),
            )

    class _FakeClient:
        def __init__(self, **_kwargs) -> None:
            self.models = _FakeModels()

    monkeypatch.setattr("app.ai.gemini_provider.genai.Client", _FakeClient)
    monkeypatch.setattr(
        "app.tailoring.summary_generator.get_ai_provider",
        lambda: GeminiProvider(
            api_key=SecretStr("AIzaTestRouteKey123"),
            model="gemini-2.5-flash",
            timeout_seconds=15.0,
        ),
    )

    resume_registry.clear()
    app.dependency_overrides[get_upload_dir] = lambda: tmp_path
    try:
        with TestClient(app) as client:
            pdf_bytes = _build_pdf(
                "Professional Summary\nSoftware developer.\n\n"
                "Technical Skills\nPython, FastAPI\n\n"
                "Work Experience\n• Built Python APIs."
            )
            upload_resp = client.post(
                "/api/v1/resumes/upload",
                files={"file": ("candidate.pdf", pdf_bytes, "application/pdf")},
            )
            assert upload_resp.status_code == 201
            resume_id = upload_resp.json()["data"]["resume_id"]

            tailor_resp = client.post(
                f"/api/v1/resumes/{resume_id}/tailor",
                json={"job_description_text": "Required Skills: Python, FastAPI, Docker"},
            )
            assert tailor_resp.status_code == 200
            data = tailor_resp.json()["data"]
            assert data["review_required"] is True
            assert data["review_status"] == "pending_user_review"
            assert data["summary"]["status"] == "rewritten"
            assert (
                data["summary"]["tailored_text"]
                == "Backend software developer experienced in Python and FastAPI services."
            )
            assert data["summary"]["requires_user_review"] is True
            assert "Docker" in data["skills"]["excluded_missing_jd_skills"]
    finally:
        app.dependency_overrides.clear()
        resume_registry.clear()


def test_ai_summary_accepts_skills_grounded_in_original_summary() -> None:
    """Verify technical and soft skills present in the original summary pass validation."""
    resume_text = (
        "Professional Summary\n"
        "Software engineer with strong communication, leadership, and RESTful API experience.\n\n"
        "Technical Skills\n"
        "Python, FastAPI"
    )
    jd_text = "Required Skills: Python, FastAPI, Communication, Leadership"
    resume, jd, match_res = _analyze_inputs(resume_text, jd_text)

    candidate = (
        "Software engineer experienced in Python, FastAPI, RESTful services, "
        "strong communication, and team leadership."
    )
    is_valid, reason = validate_generated_summary(
        candidate,
        resume_analysis=resume,
        matching_result=match_res,
    )
    assert is_valid is True, reason

    stub = _StubGeminiProvider(candidate)
    summary = generate_professional_summary(
        resume_analysis=resume,
        job_description_analysis=jd,
        matching_result=match_res,
        ai_provider=stub,
    )
    assert summary.status == "rewritten"
    assert summary.tailored_text == candidate


def test_ai_summary_accepts_skills_grounded_in_certifications() -> None:
    """Verify verified skills appearing in certifications are accepted in AI summaries."""
    resume_text = (
        "Professional Summary\n"
        "Backend engineer building web applications.\n\n"
        "Technical Skills\n"
        "Python, FastAPI\n\n"
        "Certifications\n"
        "AWS Certified Cloud Practitioner\n"
        "TensorFlow Developer Certificate"
    )
    jd_text = "Required Skills: Python, FastAPI, AWS"
    resume, jd, match_res = _analyze_inputs(resume_text, jd_text)

    candidate = (
        "Backend engineer building Python and FastAPI web applications with AWS and TensorFlow exposure."
    )
    is_valid, reason = validate_generated_summary(
        candidate,
        resume_analysis=resume,
        matching_result=match_res,
    )
    assert is_valid is True, reason

    stub = _StubGeminiProvider(candidate)
    summary = generate_professional_summary(
        resume_analysis=resume,
        job_description_analysis=jd,
        matching_result=match_res,
        ai_provider=stub,
    )
    assert summary.status == "rewritten"
    assert summary.tailored_text == candidate


def test_ai_summary_accepts_skills_grounded_in_education() -> None:
    """Verify verified skills appearing in education coursework are accepted in AI summaries."""
    resume_text = (
        "Professional Summary\n"
        "Software developer focused on data-backed applications.\n\n"
        "Technical Skills\n"
        "Python\n\n"
        "Education\n"
        "B.S. in Computer Science — Coursework: SQL, Machine Learning"
    )
    jd_text = "Required Skills: Python, SQL, Machine Learning"
    resume, jd, match_res = _analyze_inputs(resume_text, jd_text)

    candidate = (
        "Software developer applying Python, SQL, and Machine Learning to data-backed applications."
    )
    is_valid, reason = validate_generated_summary(
        candidate,
        resume_analysis=resume,
        matching_result=match_res,
    )
    assert is_valid is True, reason

    stub = _StubGeminiProvider(candidate)
    summary = generate_professional_summary(
        resume_analysis=resume,
        job_description_analysis=jd,
        matching_result=match_res,
        ai_provider=stub,
    )
    assert summary.status == "rewritten"
    assert summary.tailored_text == candidate


def test_ai_summary_still_rejects_unsupported_and_jd_only_skills() -> None:
    """Verify unverified skills absent from resume evidence remain rejected."""
    resume_text = (
        "Professional Summary\n"
        "Backend engineer building web APIs.\n\n"
        "Technical Skills\n"
        "Python, FastAPI\n\n"
        "Certifications\n"
        "AWS Certified Cloud Practitioner"
    )
    jd_text = "Required Skills: Python, FastAPI, Kubernetes, Docker"
    resume, jd, match_res = _analyze_inputs(resume_text, jd_text)

    for bad_summary in (
        "Backend engineer building Python and FastAPI web APIs using Kubernetes.",
        "Backend engineer building Python and FastAPI web APIs with leadership.",
    ):
        is_valid, reason = validate_generated_summary(
            bad_summary,
            resume_analysis=resume,
            matching_result=match_res,
        )
        assert is_valid is False
        assert reason == "Summary referenced unverified technical or soft skills."

    # Synthetic MatchedSkill without non-contact resume evidence must not unlock JD-only skills.
    synthetic_match = match_res.model_copy(
        update={
            "matched_skills": [
                *match_res.matched_skills,
                MatchedSkill(
                    name="Kubernetes",
                    category="tools",
                    requirement_level="required",
                    skill_type="technical",
                    resume_evidence_sections=[],
                ),
            ]
        }
    )
    is_valid_synth, reason_synth = validate_generated_summary(
        "Backend engineer building Python and FastAPI web APIs using Kubernetes.",
        resume_analysis=resume,
        matching_result=synthetic_match,
    )
    assert is_valid_synth is False
    assert reason_synth == "Summary referenced unverified technical or soft skills."


def test_ai_summary_rejects_skills_present_only_in_personal_info_urls() -> None:
    """Verify contact URLs in personal_information do not validate unverified technical skills."""
    resume_text = (
        "Alex Jordan\n"
        "alex@example.com | https://github.com/alexjordan\n\n"
        "Professional Summary\n"
        "Backend engineer building web APIs.\n\n"
        "Technical Skills\n"
        "Python, FastAPI"
    )
    jd_text = "Required Skills: Python, FastAPI"
    resume, jd, match_res = _analyze_inputs(resume_text, jd_text)

    candidate = "Backend engineer building Python and FastAPI web APIs with GitHub workflows."
    is_valid, reason = validate_generated_summary(
        candidate,
        resume_analysis=resume,
        matching_result=match_res,
    )
    assert is_valid is False
    assert reason == "Summary referenced unverified technical or soft skills."
