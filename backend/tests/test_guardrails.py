import json
from pathlib import Path
import uuid

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pydantic import ValidationError
import pymupdf
import pytest
from sqlalchemy.orm import sessionmaker

from app.ai import AIGenerationRequest, AIGenerationResult, AIProvider, DisabledAIProvider
from app.api.v1.endpoints.resumes import get_upload_dir
from app.core.config import Settings, settings
from app.db.session import build_engine, get_db, get_optional_db
from app.job_description.parser import analyze_job_description
from app.main import app, create_application
from app.matching.matcher import match_resume_to_job
from app.models.resume import ResumeDocument, ResumeVersion
from app.resume.analyzer import analyze_resume
from app.resume.pdf_extractor import PDFExtractionError, extract_text_from_pdf
from app.resume.registry import InMemoryResumeRegistry, ResumeMetadataRecord, resume_registry
from app.tailoring.bullet_improver import improve_experience_entries
from app.tailoring.engine import tailor_resume
from app.tailoring.schemas import TailoredBullet, TailoredExperienceEntry

pytestmark = pytest.mark.usefixtures("isolated_usage_db")


def _make_multipage_pdf(pages: list[str]) -> bytes:
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


class _CountingBulletStub(AIProvider):
    def __init__(self) -> None:
        self.calls = 0

    @property
    def provider_name(self) -> str:
        return "gemini"

    def is_configured(self) -> bool:
        return True

    def validate_configuration(self) -> None:
        return None

    def generate_text(self, request: AIGenerationRequest) -> AIGenerationResult:
        self.calls += 1
        if request.response_mime_type == "application/json":
            return AIGenerationResult(
                text=json.dumps(
                    {
                        "bullets": [
                            {"id": "0", "improved_text": "Built Python services reliably."}
                        ]
                    }
                ),
                provider="gemini",
                model="gemini-2.5-flash",
            )
        return AIGenerationResult(
            text="Software developer experienced in Python backend services.",
            provider="gemini",
            model="gemini-2.5-flash",
        )


def test_guardrail_settings_defaults_and_invalid_values() -> None:
    """Verify guardrail defaults and rejection of zero/negative integers."""
    clean = Settings(_env_file=None)
    assert clean.MAX_PDF_PAGES == 15
    assert clean.MAX_EXTRACTED_TEXT_CHARS == 100_000
    assert clean.MAX_REGISTRY_ENTRIES == 500
    assert clean.MAX_AI_BULLETS_PER_REQUEST == 25

    for bad_kwargs in (
        {"MAX_PDF_PAGES": 0},
        {"MAX_PDF_PAGES": -2},
        {"MAX_EXTRACTED_TEXT_CHARS": 0},
        {"MAX_EXTRACTED_TEXT_CHARS": -10},
        {"MAX_REGISTRY_ENTRIES": 0},
        {"MAX_AI_BULLETS_PER_REQUEST": 0},
    ):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, **bad_kwargs)


def test_pdf_page_limit_on_upload_and_existing_extraction(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify page limit returns 413 on upload/extraction and deletes rejected uploads."""
    monkeypatch.setattr(settings, "MAX_PDF_PAGES", 2)
    resume_registry.clear()
    app.dependency_overrides[get_upload_dir] = lambda: tmp_path

    try:
        with TestClient(app) as client:
            ok_pdf = _make_multipage_pdf(["Page 1\nPython", "Page 2\nFastAPI"])
            ok_resp = client.post(
                "/api/v1/resumes/upload",
                files={"file": ("two_pages.pdf", ok_pdf, "application/pdf")},
            )
            assert ok_resp.status_code == 201
            ok_id = ok_resp.json()["data"]["resume_id"]
            assert client.post(f"/api/v1/resumes/{ok_id}/extract").status_code == 200

            # Over-limit PDF (3 pages > 2) must be rejected with 413 and removed from disk.
            big_pdf = _make_multipage_pdf(["P1", "P2", "P3"])
            bad_resp = client.post(
                "/api/v1/resumes/upload",
                files={"file": ("three_pages.pdf", big_pdf, "application/pdf")},
            )
            assert bad_resp.status_code == 413
            assert "2 pages" in bad_resp.json()["detail"]
            assert [p.name for p in tmp_path.iterdir()] == [f"{ok_id}.pdf"]

            # Pre-existing stored PDF exceeding limit (e.g. if limit lowered after upload)
            # is still rejected during extraction/analysis with 413.
            monkeypatch.setattr(settings, "MAX_PDF_PAGES", 1)
            ext_resp = client.post(f"/api/v1/resumes/{ok_id}/extract")
            assert ext_resp.status_code == 413
            an_resp = client.post(f"/api/v1/resumes/{ok_id}/analyze")
            assert an_resp.status_code == 413
    finally:
        app.dependency_overrides.clear()
        resume_registry.clear()


def test_extracted_text_char_limit_enforced_before_downstream_analysis(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify oversized extracted text raises 422 without truncation or downstream parsing."""
    long_line = "Python backend engineering text " * 25
    pdf_bytes = _make_multipage_pdf([long_line, long_line])
    pdf_path = tmp_path / "dense.pdf"
    pdf_path.write_bytes(pdf_bytes)

    full_result = extract_text_from_pdf(pdf_path, "dense.pdf", max_extracted_chars=5000)
    assert len(full_result.raw_text) > 100

    with pytest.raises(PDFExtractionError) as exc_info:
        extract_text_from_pdf(pdf_path, "dense.pdf", max_extracted_chars=100)
    assert exc_info.value.status_code == 422

    # Endpoint check: downstream detect_resume_sections must never run when char limit fails.
    def _must_not_run(*_args, **_kwargs):
        raise AssertionError("Section detection should not run past MAX_EXTRACTED_TEXT_CHARS")

    monkeypatch.setattr("app.resume.analyzer.detect_resume_sections", _must_not_run)
    monkeypatch.setattr(settings, "MAX_EXTRACTED_TEXT_CHARS", 100)

    resume_id = str(uuid.uuid4())
    stored_path = tmp_path / f"{resume_id}.pdf"
    stored_path.write_bytes(pdf_bytes)
    resume_registry.clear()
    resume_registry.register(
        ResumeMetadataRecord(
            resume_id=resume_id,
            filename="dense.pdf",
            stored_filename=f"{resume_id}.pdf",
            file_size=len(pdf_bytes),
        )
    )
    app.dependency_overrides[get_upload_dir] = lambda: tmp_path
    try:
        with TestClient(app) as client:
            resp = client.post(f"/api/v1/resumes/{resume_id}/analyze")
            assert resp.status_code == 422
            assert "100 characters" in resp.json()["detail"]
    finally:
        app.dependency_overrides.clear()
        resume_registry.clear()


def test_ai_bullet_limit_enforced_without_dropping_or_altering_deterministic_fallback() -> None:
    """Verify <= limit allows AI, > limit skips AI cleanly, and AI_PROVIDER=none stays unchanged."""
    jd = analyze_job_description("Required Skills: Python")
    bullets = [f"• Built Python service module {i}" for i in range(4)]
    resume_text = "Work Experience\nAcme Corp\n" + "\n".join(bullets)
    resume = analyze_resume("b-id", resume_text, "r.pdf", 1)
    match_res = match_resume_to_job(resume, jd)

    # At limit (4 <= 4): AI provider runs cleanly.
    at_limit_stub = _CountingBulletStub()
    entries = [
        TailoredExperienceEntry(
            header="Acme Corp",
            source_section="work_experience",
            matched_jd_skills=["Python"],
            bullets=[
                TailoredBullet(
                    original_text=f"Built Python service module {i}",
                    tailored_text=f"Built Python service module {i}",
                    status="retained",
                    source_section="work_experience",
                    matched_jd_skills=["Python"],
                    change_explanation="Retained original wording.",
                    requires_user_review=True,
                )
                for i in range(4)
            ],
            requires_user_review=True,
        )
    ]
    improve_experience_entries(
        entries,
        job_description_analysis=jd,
        matching_result=match_res,
        ai_provider=at_limit_stub,
        max_ai_bullets=4,
    )
    assert at_limit_stub.calls == 1

    # Above limit (4 > 3): Gemini call is skipped cleanly, all 4 original bullets preserved.
    over_limit_stub = _CountingBulletStub()
    status_val, over_entries = improve_experience_entries(
        entries,
        job_description_analysis=jd,
        matching_result=match_res,
        ai_provider=over_limit_stub,
        max_ai_bullets=3,
    )
    assert over_limit_stub.calls == 0
    assert status_val == "retained"
    assert len(over_entries[0].bullets) == 4
    assert [b.tailored_text for b in over_entries[0].bullets] == [
        f"Built Python service module {i}" for i in range(4)
    ]
    assert all("exceeded the configured limit of 3" in b.change_explanation for b in over_entries[0].bullets)

    # Through full tailor_resume with limit exceeded via settings:
    many_bullets_text = (
        "Professional Summary\nSoftware engineer.\n\n"
        "Technical Skills\nPython\n\n"
        "Work Experience\nAcme Corp\n"
        + "\n".join(f"• Responsible for building Python component {i}" for i in range(26))
    )
    big_resume = analyze_resume("many-b", many_bullets_text, "big.pdf", 1)
    big_match = match_resume_to_job(big_resume, jd)

    provider_stub = _CountingBulletStub()
    tailored_ai = tailor_resume(big_resume, jd, big_match, ai_provider=provider_stub)
    # Summary calls once, bullet improvement skipped because 26 > 25!
    assert provider_stub.calls == 1
    assert len(tailored_ai.experience_entries[0].bullets) == 26
    assert any("bullet limit was exceeded" in msg for msg in tailored_ai.change_explanations)
    assert tailored_ai.experience_entries[0].bullets[0].tailored_text.startswith("Built Python")

    # With AI_PROVIDER=none, deterministic behavior runs identically without skip notices.
    tailored_det = tailor_resume(big_resume, jd, big_match, ai_provider=DisabledAIProvider())
    assert len(tailored_det.experience_entries[0].bullets) == 26
    assert not any("bullet limit was exceeded" in msg for msg in tailored_det.change_explanations)


def test_bounded_registry_evicts_oldest_without_touching_files_or_db(tmp_path: Path) -> None:
    """Verify FIFO capacity eviction keeps files and persisted SQLite records intact."""
    default_reg = InMemoryResumeRegistry()
    assert default_reg.max_entries == 500

    bounded = InMemoryResumeRegistry(max_entries=3)
    for idx in range(4):
        bounded.register(
            ResumeMetadataRecord(
                resume_id=f"id-{idx}",
                filename=f"f{idx}.pdf",
                stored_filename=f"id-{idx}.pdf",
                file_size=100 + idx,
            )
        )
    assert len(bounded) == 3
    assert bounded.get("id-0") is None
    assert bounded.get("id-1") is not None
    assert bounded.get("id-3") is not None

    # End-to-end persistence check: evicting a global registry entry preserves file & DB rows.
    db_path = tmp_path / "guardrail_reg.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")

    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    eng = build_engine(db_url)
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    def _override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    resume_registry.clear()
    app_instance = create_application()
    app_instance.dependency_overrides[get_upload_dir] = lambda: upload_dir
    app_instance.dependency_overrides[get_db] = _override_db
    app_instance.dependency_overrides[get_optional_db] = _override_db

    try:
        with TestClient(app_instance) as client:
            pdf_bytes = _make_multipage_pdf(["Technical Skills\nPython"])
            up = client.post(
                "/api/v1/resumes/upload",
                files={"file": ("saved.pdf", pdf_bytes, "application/pdf")},
            )
            assert up.status_code == 201
            saved_id = up.json()["data"]["resume_id"]

            # Save a version, then simulate registry eviction via clear() / capacity overflow.
            ver = client.post(
                f"/api/v1/resumes/{saved_id}/versions",
                json={
                    "draft": {
                        "summary": "Python engineer.",
                        "technical_skills": ["Python"],
                        "soft_skills": [],
                        "work_experience": [],
                        "internships": [],
                        "projects": [],
                        "education": None,
                        "certifications": None,
                    }
                },
            )
            assert ver.status_code == 201

            resume_registry.clear()
            assert (upload_dir / f"{saved_id}.pdf").is_file()
            with session_factory() as db:
                assert db.get(ResumeDocument, uuid.UUID(saved_id)) is not None
                assert len(db.query(ResumeVersion).all()) == 1

            # Subsequent DB-backed lookup still works even after memory eviction.
            assert client.get(f"/api/v1/resumes/{saved_id}/versions").status_code == 200
            assert client.post(f"/api/v1/resumes/{saved_id}/extract").status_code == 200
    finally:
        app_instance.dependency_overrides.clear()
        eng.dispose()
        resume_registry.clear()
