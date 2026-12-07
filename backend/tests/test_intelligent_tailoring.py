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
    AIRateLimitError,
    DisabledAIProvider,
)
from app.api.v1.endpoints.resumes import get_upload_dir
from app.core.config import settings
from app.job_description.parser import analyze_job_description
from app.main import app
from app.matching.matcher import match_resume_to_job
from app.resume.analyzer import analyze_resume
from app.resume.registry import resume_registry
from app.tailoring.engine import tailor_resume
from app.tailoring.schemas import TailoredResumeData

pytestmark = pytest.mark.usefixtures("isolated_usage_db")


class _RecordingGeminiStub(AIProvider):
    """Test stub simulating Gemini summary + bullet JSON generation without live calls."""

    def __init__(self, summary_text: str, bullet_items: list[dict[str, str]]) -> None:
        self._summary_text = summary_text
        self._bullet_items = bullet_items
        self.prompts: list[str] = []

    @property
    def provider_name(self) -> str:
        return "gemini"

    def is_configured(self) -> bool:
        return True

    def validate_configuration(self) -> None:
        return None

    def generate_text(self, request: AIGenerationRequest) -> AIGenerationResult:
        self.prompts.append(request.prompt)
        if request.response_mime_type == "application/json":
            return AIGenerationResult(
                text=json.dumps({"bullets": self._bullet_items}),
                provider="gemini",
                model="gemini-2.5-flash",
            )
        return AIGenerationResult(
            text=self._summary_text,
            provider="gemini",
            model="gemini-2.5-flash",
        )


def _prepare(resume_text: str, jd_text: str):
    resume = analyze_resume("intel-tailor-id", resume_text, "candidate.pdf", page_count=1)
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


def test_required_skills_outrank_preferred_skills_in_experience_and_projects() -> None:
    """Verify required JD skill matches sort ahead of preferred-only matches everywhere."""
    resume_text = (
        "Professional Summary\nSoftware developer.\n\n"
        "Technical Skills\nHTML, CSS, PostgreSQL, Python\n\n"
        "Work Experience\n"
        "Frontend Co | UI Developer (2021 - 2022)\n"
        "• Built responsive HTML and CSS marketing pages\n\n"
        "Backend Co | API Developer (2022 - 2025)\n"
        "• Built internal reporting tools in HTML\n"
        "• Engineered Python backend APIs\n\n"
        "Projects\n"
        "Portfolio Site\n"
        "• Built HTML and CSS static layouts\n\n"
        "Data Worker\n"
        "• Built Python processing pipeline\n\n"
        "Education\nB.S. in Computer Science (2020)\n\n"
        "Certifications\nAWS Certified Developer - Associate"
    )
    jd_text = (
        "Required Skills: Python, Docker\n"
        "Preferred Skills: HTML, CSS\n"
        "Education: Master's degree"
    )
    resume, jd, match_res = _prepare(resume_text, jd_text)

    tailored = tailor_resume(resume, jd, match_res, ai_provider=DisabledAIProvider())

    # Skills order: required match (Python), then preferred matches (HTML, CSS), then non-matched (PostgreSQL).
    assert [s.name for s in tailored.skills.prioritized_technical_skills] == [
        "Python",
        "HTML",
        "CSS",
        "PostgreSQL",
    ]
    assert tailored.skills.prioritized_technical_skills[0].requirement_level == "required"
    assert tailored.skills.prioritized_technical_skills[1].requirement_level == "preferred"

    # Missing JD skills kept strictly separated and never added.
    assert tailored.skills.excluded_missing_jd_skills == ["Docker"]
    assert any("Missing JD skills excluded" in note for note in tailored.change_explanations)
    assert any("Unverified JD requirements" in note for note in tailored.change_explanations)

    # Backend Co (1 required match = 2 pts) outranks Frontend Co (2 preferred = 2 pts, 1 req tiebreak).
    assert tailored.experience_entries[0].header == "Backend Co | API Developer (2022 - 2025)"
    # Inside Backend Co, Python bullet (required) sorts ahead of HTML bullet (preferred).
    assert tailored.experience_entries[0].bullets[0].matched_jd_skills == ["Python"]
    assert tailored.experience_entries[0].bullets[1].matched_jd_skills == ["HTML"]

    # Data Worker (Python = required) sorts ahead of Portfolio Site (HTML, CSS = preferred).
    assert tailored.projects[0].project_title == "Data Worker"
    assert tailored.projects[1].project_title == "Portfolio Site"

    # Education & Certifications remain verbatim despite JD asking for Master's degree.
    assert tailored.education.tailored_content == "B.S. in Computer Science (2020)"
    assert tailored.certifications.tailored_content == "AWS Certified Developer - Associate"
    assert "Master" not in (tailored.education.tailored_content or "")


def test_intelligent_ai_tailoring_highlights_required_skills_and_preserves_provenance() -> None:
    """Verify Gemini receives required vs preferred skill hierarchy and preserves source sections."""
    resume_text = (
        "Professional Summary\nDeveloper working on web platforms.\n\n"
        "Technical Skills\nHTML, Python, FastAPI\n\n"
        "Work Experience\n"
        "Acme Corp | Engineer (2022 - 2025)\n"
        "• Responsible for building Python and FastAPI endpoints\n"
        "• Worked on HTML admin screens\n\n"
        "Projects\n"
        "API Proxy\n"
        "• Built FastAPI proxy routes"
    )
    jd_text = "Required Skills: Python, FastAPI, Docker\nPreferred Skills: HTML"
    resume, jd, match_res = _prepare(resume_text, jd_text)

    stub = _RecordingGeminiStub(
        summary_text="Developer experienced in Python and FastAPI web platforms, plus HTML.",
        bullet_items=[
            {"id": "0", "improved_text": "Built Python and FastAPI endpoints cleanly."},
            {"id": "1", "improved_text": "Contributed to HTML admin screens."},
        ],
    )
    tailored = tailor_resume(resume, jd, match_res, ai_provider=stub)

    assert len(stub.prompts) == 2
    assert "Matched Required JD Skills: Python, FastAPI" in stub.prompts[0]
    assert "Matched Preferred JD Skills: HTML" in stub.prompts[0]
    assert 'matched_skills="Python, FastAPI"' in stub.prompts[1]

    assert tailored.summary.status == "rewritten"
    assert "professional_summary" in tailored.summary.source_sections
    assert "work_experience" in tailored.source_evidence_sections
    assert "projects" in tailored.source_evidence_sections
    assert tailored.review_required is True
    assert tailored.review_status == "pending_user_review"
    assert "Docker" in tailored.skills.excluded_missing_jd_skills


def test_gemini_failure_during_tailoring_falls_back_gracefully_with_provenance() -> None:
    """Verify rate-limit/provider failure falls back cleanly without losing factual tailoring."""

    class _RateLimitedProvider(AIProvider):
        @property
        def provider_name(self) -> str:
            return "gemini"

        def is_configured(self) -> bool:
            return True

        def validate_configuration(self) -> None:
            return None

        def generate_text(self, request: AIGenerationRequest) -> AIGenerationResult:
            raise AIRateLimitError(provider="gemini", retry_after_seconds=60)

    resume_text = (
        "Professional Summary\nSoftware developer.\n\n"
        "Technical Skills\nPython, FastAPI\n\n"
        "Work Experience\n"
        "Acme Corp | Developer\n"
        "• Built FastAPI backend endpoints\n\n"
        "Education\nB.S. Computer Science"
    )
    jd_text = "Required Skills: Python, FastAPI, Kubernetes"
    resume, jd, match_res = _prepare(resume_text, jd_text)

    tailored = tailor_resume(resume, jd, match_res, ai_provider=_RateLimitedProvider())
    assert tailored.summary.tailored_text is not None
    assert "FastAPI" in tailored.summary.tailored_text
    assert tailored.experience_entries[0].bullets[0].tailored_text == "Built FastAPI backend endpoints"
    assert tailored.skills.excluded_missing_jd_skills == ["Kubernetes"]
    assert tailored.education.tailored_content == "B.S. Computer Science"
    assert tailored.review_required is True


def test_intelligent_tailoring_anti_fabrication_and_route_integration(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify full route pipeline keeps fabricated AI claims out while preserving compatibility."""
    outcomes = iter(
        [
            # Summary tries to sneak in missing JD skill Kubernetes -> must fall back safely.
            "Software developer with Kubernetes and Python experience.",
            # Bullet tries to invent percentage metric -> must preserve original bullet.
            json.dumps(
                {
                    "bullets": [
                        {
                            "id": "0",
                            "improved_text": "Built Python services reducing latency by 35%.",
                        }
                    ]
                }
            ),
        ]
    )

    class _FakeModels:
        def generate_content(self, **_kwargs):
            return SimpleNamespace(text=next(outcomes), usage_metadata=None)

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
                "Work Experience\nAcme Corp\n• Built Python services\n\n"
                "Education\nB.S. Computer Science"
            )
            up_resp = client.post(
                "/api/v1/resumes/upload",
                files={"file": ("tailor_check.pdf", pdf_bytes, "application/pdf")},
            )
            assert up_resp.status_code == 201
            resume_id = up_resp.json()["data"]["resume_id"]

            tailor_resp = client.post(
                f"/api/v1/resumes/{resume_id}/tailor",
                json={"job_description_text": "Required Skills: Python, Kubernetes"},
            )
            assert tailor_resp.status_code == 200
            data = tailor_resp.json()["data"]
            assert "Kubernetes" not in (data["summary"]["tailored_text"] or "")
            assert "Kubernetes" in data["skills"]["excluded_missing_jd_skills"]
            assert data["experience_entries"][0]["bullets"][0]["tailored_text"] == (
                "Built Python services"
            )
            assert data["review_required"] is True
            assert data["review_status"] == "pending_user_review"
    finally:
        app.dependency_overrides.clear()
        resume_registry.clear()


def test_generation_metadata_and_disclaimer_cover_all_modes() -> None:
    """Verify generation metadata and disclaimer match actual per-section AI vs deterministic outcomes."""
    resume_text = (
        "Professional Summary\n"
        "Software engineer building web services.\n\n"
        "Technical Skills\n"
        "Python, FastAPI\n\n"
        "Work Experience\n"
        "Acme Corp | Software Engineer\n"
        "• Responsible for building Python APIs with FastAPI.\n\n"
        "Education\n"
        "B.S. Computer Science"
    )
    jd_text = "Required Skills: Python, FastAPI, Kubernetes"
    resume, jd, match_res = _prepare(resume_text, jd_text)

    # 1. Entirely deterministic
    det = tailor_resume(resume, jd, match_res, ai_provider=DisabledAIProvider())
    assert det.generation_metadata.mode == "deterministic"
    assert det.generation_metadata.summary == "deterministic"
    assert det.generation_metadata.experience_bullets == "deterministic"
    assert det.generation_metadata.deterministic_sections == [
        "skills",
        "projects",
        "education",
        "certifications",
    ]
    assert "generated deterministically" in det.disclaimer.lower()

    # 2. AI-generated summary AND experience bullets (alongside deterministic sections)
    both_ai = tailor_resume(
        resume,
        jd,
        match_res,
        ai_provider=_RecordingGeminiStub(
            summary_text="Software engineer focused on Python and FastAPI web services.",
            bullet_items=[{"id": "0", "improved_text": "Built Python APIs with FastAPI."}],
        ),
    )
    assert both_ai.generation_metadata.mode == "ai_assisted"
    assert both_ai.generation_metadata.summary == "ai_assisted"
    assert both_ai.generation_metadata.experience_bullets == "ai_assisted"
    assert "professional summary and experience bullets" in both_ai.disclaimer.lower()
    assert "deterministic processing for skills, projects, education, and certifications" in both_ai.disclaimer.lower()
    assert "generated deterministically" not in both_ai.disclaimer.lower()

    # 3. Mixed: AI summary + deterministic fallback experience bullets (bullet attempts metric invention)
    ai_sum_det_exp = tailor_resume(
        resume,
        jd,
        match_res,
        ai_provider=_RecordingGeminiStub(
            summary_text="Software engineer focused on Python and FastAPI web services.",
            bullet_items=[
                {"id": "0", "improved_text": "Built Python APIs with FastAPI reducing latency by 50%."}
            ],
        ),
    )
    assert ai_sum_det_exp.generation_metadata.mode == "mixed"
    assert ai_sum_det_exp.generation_metadata.summary == "ai_assisted"
    assert ai_sum_det_exp.generation_metadata.experience_bullets == "deterministic_fallback"
    assert "mixed generation" in ai_sum_det_exp.disclaimer.lower()
    assert "professional summary was generated with ai assistance" in ai_sum_det_exp.disclaimer.lower()
    assert "experience bullets used deterministic fallback" in ai_sum_det_exp.disclaimer.lower()

    # 4. Mixed: Deterministic fallback summary (attempts missing skill) + AI experience bullets
    det_sum_ai_exp = tailor_resume(
        resume,
        jd,
        match_res,
        ai_provider=_RecordingGeminiStub(
            summary_text="Software engineer experienced in Python, FastAPI, and Kubernetes.",
            bullet_items=[{"id": "0", "improved_text": "Built Python APIs with FastAPI."}],
        ),
    )
    assert det_sum_ai_exp.generation_metadata.mode == "mixed"
    assert det_sum_ai_exp.generation_metadata.summary == "deterministic_fallback"
    assert det_sum_ai_exp.generation_metadata.experience_bullets == "ai_assisted"
    assert "mixed generation" in det_sum_ai_exp.disclaimer.lower()
    assert "experience bullets were generated with ai assistance" in det_sum_ai_exp.disclaimer.lower()
    assert "professional summary used deterministic fallback" in det_sum_ai_exp.disclaimer.lower()


def test_tailored_resume_data_generation_metadata_backward_compatibility() -> None:
    """Verify older TailoredResumeData payloads omitting generation_metadata still validate cleanly."""
    resume, jd, match_res = _prepare(
        "Technical Skills\nPython\n\nWork Experience\nAcme\n• Built Python scripts.",
        "Required Skills: Python",
    )
    tailored = tailor_resume(resume, jd, match_res, ai_provider=DisabledAIProvider())
    legacy_payload = tailored.model_dump()
    legacy_payload.pop("generation_metadata")

    restored = TailoredResumeData.model_validate(legacy_payload)
    assert restored.generation_metadata.mode == "deterministic"
    assert restored.generation_metadata.summary == "deterministic"
    assert restored.generation_metadata.experience_bullets == "deterministic"
