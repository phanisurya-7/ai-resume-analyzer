"""Regression tests for Phase 8.3.2: prompt-length pre-checks and safe deterministic fallback."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import SecretStr
import pymupdf
import pytest
from sqlalchemy.orm import sessionmaker

from app.ai import (
    MAX_AI_PROMPT_CHARS,
    AIGenerationRequest,
    AIGenerationResult,
    AIProvider,
    build_validated_ai_request,
)
from app.api.v1.resume_helpers import get_upload_dir
from app.core.config import settings
from app.db.base import utc_now
import app.db.session as db_session
from app.job_description.parser import analyze_job_description
from app.matching.matcher import match_resume_to_job
from app.main import app
from app.models.usage import AiDailyUsage, AiTailorCache
from app.resume.analyzer import analyze_resume
from app.resume.registry import resume_registry
from app.tailoring.bullet_improver import improve_experience_entries
from app.tailoring.schemas import TailoredBullet, TailoredExperienceEntry
from app.tailoring.summary_generator import generate_professional_summary
from app.usage import TailoringExecutionState


def _make_migrated_sqlite_factory(tmp_path: Path, name: str = "prompt_limit.db"):
    db_path = tmp_path / name
    db_url = f"sqlite:///{db_path.as_posix()}"
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")

    engine = db_session.build_engine(db_url)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    return engine, factory


def _build_pdf_bytes(text: str) -> bytes:
    doc = pymupdf.open()
    lines = text.splitlines()
    page = doc.new_page(width=20000, height=842)
    y = 40
    for line in lines:
        if y > 780:
            page = doc.new_page(width=20000, height=842)
            y = 40
        page.insert_text((36, y), line, fontsize=8)
        y += 12
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


class _CountingStubProvider(AIProvider):
    def __init__(self, response_text: str) -> None:
        self._response_text = response_text
        self.calls: int = 0
        self.seen_prompt_lengths: list[int] = []

    @property
    def provider_name(self) -> str:
        return "gemini"

    def is_configured(self) -> bool:
        return True

    def validate_configuration(self) -> None:
        return None

    def generate_text(self, request: AIGenerationRequest) -> AIGenerationResult:
        self.calls += 1
        self.seen_prompt_lengths.append(len(request.prompt))
        return AIGenerationResult(
            text=self._response_text,
            provider="gemini",
            model="gemini-2.5-flash",
            input_tokens=25,
            output_tokens=10,
        )


def test_build_validated_ai_request_boundary() -> None:
    """Verify helper accepts prompts up to MAX_AI_PROMPT_CHARS and rejects above without error."""
    at_limit = build_validated_ai_request(prompt="a" * MAX_AI_PROMPT_CHARS)
    assert at_limit is not None
    assert len(at_limit.prompt) == MAX_AI_PROMPT_CHARS

    over_limit = build_validated_ai_request(prompt="a" * (MAX_AI_PROMPT_CHARS + 1))
    assert over_limit is None

    blank = build_validated_ai_request(prompt="   ")
    assert blank is None


def test_summary_prompt_just_below_and_above_limit(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Allow near-limit summary prompts; safely fall back without budget/provider call above limit."""
    engine, factory = _make_migrated_sqlite_factory(tmp_path, "summary_limit.db")
    monkeypatch.setattr(settings, "AI_DAILY_MAX_REQUESTS", 10)
    today = utc_now().date()

    resume_text = (
        "Professional Summary\n"
        "Software engineer building web services.\n\n"
        "Technical Skills\n"
        "Python, FastAPI, PostgreSQL"
    )
    jd_text = "Required Skills: Python, FastAPI"
    resume = analyze_resume("sum-limit-1", resume_text, "resume.pdf", page_count=1)
    jd = analyze_job_description(jd_text)
    match_res = match_resume_to_job(resume, jd)

    try:
        # 1. Just below MAX_AI_PROMPT_CHARS -> runs provider and reserves 1 budget slot.
        with factory() as db:
            stub_ok = _CountingStubProvider(
                "Software engineer experienced with Python and FastAPI web services."
            )
            near_limit_prompt = (
                "Verified Resume Information:\n- Existing Summary/Objective: Software engineer.\n"
                + ("x" * (MAX_AI_PROMPT_CHARS - 120))
            )
            assert len(near_limit_prompt) <= MAX_AI_PROMPT_CHARS
            state_ok = TailoringExecutionState()
            with patch(
                "app.tailoring.summary_generator._build_summary_prompt",
                return_value=near_limit_prompt,
            ):
                res_ok = generate_professional_summary(
                    resume_analysis=resume,
                    job_description_analysis=jd,
                    matching_result=match_res,
                    ai_provider=stub_ok,
                    db=db,
                    execution_state=state_ok,
                )
            assert stub_ok.calls == 1
            assert stub_ok.seen_prompt_lengths == [len(near_limit_prompt)]
            assert res_ok.status == "rewritten"
            assert state_ok.is_cacheable is True
            row = db.get(AiDailyUsage, today)
            assert row is not None and row.request_count == 1

        # 2. Above MAX_AI_PROMPT_CHARS -> skips provider, reserves 0 slots, deterministic fallback, uncacheable.
        with factory() as db:
            stub_over = _CountingStubProvider("Should never execute.")
            oversized_prompt = "Oversized summary prompt " + ("y" * MAX_AI_PROMPT_CHARS)
            assert len(oversized_prompt) > MAX_AI_PROMPT_CHARS
            state_over = TailoringExecutionState()
            with patch(
                "app.tailoring.summary_generator._build_summary_prompt",
                return_value=oversized_prompt,
            ):
                res_over = generate_professional_summary(
                    resume_analysis=resume,
                    job_description_analysis=jd,
                    matching_result=match_res,
                    ai_provider=stub_over,
                    db=db,
                    execution_state=state_over,
                )
            assert stub_over.calls == 0
            assert res_over.status == "rewritten"
            assert res_over.tailored_text is not None
            assert "Python" in res_over.tailored_text
            assert "exceeded the supported input size" in res_over.change_explanation.lower()
            assert res_over.requires_user_review is True
            assert state_over.input_too_large is True
            assert state_over.is_cacheable is False
            db.expire_all()
            row = db.get(AiDailyUsage, today)
            assert row is not None and row.request_count == 1
    finally:
        engine.dispose()


def test_oversized_bullet_prompt_with_many_long_bullets_skips_ai_and_budget(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Reproduce 20+ very long bullets (>32k prompt) and confirm safe retention without 500 or quota loss."""
    engine, factory = _make_migrated_sqlite_factory(tmp_path, "bullets_limit.db")
    monkeypatch.setattr(settings, "AI_DAILY_MAX_REQUESTS", 10)
    today = utc_now().date()

    long_bullets = [
        f"Built distributed Python service module {idx} handling internal API workflows: "
        + ("details " * 200)
        for idx in range(22)
    ]
    entries = [
        TailoredExperienceEntry(
            header="Acme Corp — Backend Engineer",
            source_section="work_experience",
            matched_jd_skills=["Python"],
            bullets=[
                TailoredBullet(
                    original_text=text,
                    tailored_text=text,
                    status="retained",
                    source_section="work_experience",
                    matched_jd_skills=["Python"],
                    change_explanation="Retained original wording.",
                    requires_user_review=True,
                )
                for text in long_bullets
            ],
            requires_user_review=True,
        )
    ]
    jd = analyze_job_description("Required Skills: Python, FastAPI")
    resume = analyze_resume(
        "long-bullets-id",
        "Technical Skills\nPython\n\nWork Experience\nAcme Corp\n"
        + "\n".join(f"• {b}" for b in long_bullets),
        "long.pdf",
        page_count=3,
    )
    match_res = match_resume_to_job(resume, jd)

    try:
        with factory() as db:
            stub = _CountingStubProvider('{"bullets": []}')
            state = TailoringExecutionState()
            exp_status, updated_entries = improve_experience_entries(
                entries,
                job_description_analysis=jd,
                matching_result=match_res,
                ai_provider=stub,
                db=db,
                execution_state=state,
            )

            assert stub.calls == 0
            assert exp_status == "retained"
            assert state.input_too_large is True
            assert state.is_cacheable is False
            assert db.get(AiDailyUsage, today) is None
            for idx, bullet in enumerate(updated_entries[0].bullets):
                assert bullet.original_text == long_bullets[idx]
                assert bullet.tailored_text == long_bullets[idx]
                assert bullet.status == "retained"
                assert "exceeded the supported input size" in bullet.change_explanation.lower()
                assert bullet.requires_user_review is True
    finally:
        engine.dispose()


def test_tailor_api_returns_200_and_never_caches_when_bullet_prompt_exceeds_32k(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """End-to-end /tailor with 22 long bullets (>32k prompt) avoids HTTP 500 and preserves originals."""
    engine, factory = _make_migrated_sqlite_factory(tmp_path, "route_oversized.db")
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    today = utc_now().date()

    sdk_calls = {"count": 0}

    class _FakeModels:
        def generate_content(self, **_kwargs):
            sdk_calls["count"] += 1
            return SimpleNamespace(
                text="Backend engineer experienced with Python and FastAPI web APIs.",
                usage_metadata=SimpleNamespace(prompt_token_count=35, candidates_token_count=12),
            )

    class _FakeClient:
        def __init__(self, **_kwargs) -> None:
            self.models = _FakeModels()

    resume_registry.clear()
    app.dependency_overrides[get_upload_dir] = lambda: upload_dir
    monkeypatch.setattr("app.ai.gemini_provider.genai.Client", _FakeClient)
    monkeypatch.setattr(settings, "AI_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", SecretStr("AIzaPromptLimitKey123"))
    monkeypatch.setattr(settings, "AI_DAILY_MAX_REQUESTS", 10)
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", False)

    # 22 long single-line bullets (~1,600 chars each = ~35,200 chars total < 100k limit, <= 15 pages).
    bullet_lines = [
        f"• Built Python service {i} handling data processing " + ("payload " * 200)
        for i in range(22)
    ]
    resume_text = "\n".join(
        [
            "Professional Summary",
            "Software developer.",
            "",
            "Technical Skills",
            "Python, FastAPI",
            "",
            "Work Experience",
            "Acme Corp — Developer",
            *bullet_lines,
        ]
    )
    assert len(resume_text) < settings.MAX_EXTRACTED_TEXT_CHARS

    try:
        with patch("app.db.session.SessionLocal", factory), TestClient(app) as client:
            up_resp = client.post(
                "/api/v1/resumes/upload",
                files={"file": ("long_bullets.pdf", _build_pdf_bytes(resume_text), "application/pdf")},
            )
            assert up_resp.status_code == 201
            resume_id = up_resp.json()["data"]["resume_id"]

            tailor_resp = client.post(
                f"/api/v1/resumes/{resume_id}/tailor",
                json={"job_description_text": "Required Skills: Python, FastAPI"},
            )
            assert tailor_resp.status_code == 200
            data = tailor_resp.json()["data"]
            assert data["review_required"] is True
            assert data["review_status"] == "pending_user_review"
            assert data["summary"]["status"] == "rewritten"
            # Only the valid summary ran on Gemini; oversized bullet prompt did NOT call SDK!
            assert sdk_calls["count"] == 1
            assert any(
                "exceeded the supported input size" in exp.lower()
                for exp in data["change_explanations"]
            )
            returned_bullets = [
                b for entry in data["experience_entries"] for b in entry["bullets"]
            ]
            assert len(returned_bullets) == 22
            assert all(b["tailored_text"] == b["original_text"] for b in returned_bullets)

        with factory() as db:
            row = db.get(AiDailyUsage, today)
            assert row is not None and row.request_count == 1
            assert db.query(AiTailorCache).count() == 0
    finally:
        app.dependency_overrides.clear()
        resume_registry.clear()
        engine.dispose()
