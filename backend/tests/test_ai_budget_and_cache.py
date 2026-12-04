"""Tests for Step 5: Global daily Gemini budget, token accounting, and tailoring cache."""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import json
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
    AIGenerationRequest,
    AIGenerationResult,
    AIProvider,
    AIServiceError,
    DisabledAIProvider,
    GeminiProvider,
)
from app.api.v1.resume_helpers import get_upload_dir
from app.ats.scorer import calculate_ats_score
from app.core.config import settings
from app.db.base import utc_now
import app.db.session as db_session
from app.job_description.parser import analyze_job_description
from app.main import app
from app.matching.matcher import match_resume_to_job
from app.models.usage import AiDailyUsage, AiTailorCache, ApiRateLimitCounter
from app.resume.analyzer import analyze_resume
from app.resume.registry import resume_registry
from app.tailoring.bullet_improver import improve_experience_entries
from app.tailoring.engine import tailor_resume
from app.tailoring.summary_generator import generate_professional_summary
from app.usage import (
    UsagePersistenceError,
    build_tailor_cache_key,
)


def _build_pdf_bytes(text: str) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _make_migrated_sqlite_factory(tmp_path: Path, name: str = "budget_cache.db"):
    db_path = tmp_path / name
    db_url = f"sqlite:///{db_path.as_posix()}"
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")

    engine = db_session.build_engine(db_url)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    return engine, factory


class _CountingStubProvider(AIProvider):
    """Stub Gemini provider returning deterministic summary/bullet outputs with token metadata."""

    def __init__(
        self,
        *,
        summary_text: str = "Software engineer experienced in building Python and FastAPI APIs.",
        bullets_json: str | None = None,
        input_tokens: int | None = 40,
        output_tokens: int | None = 15,
        raise_exc: Exception | None = None,
        assert_no_open_tx_db=None,
    ) -> None:
        self.summary_text = summary_text
        self.bullets_json = bullets_json or json.dumps(
            {
                "bullets": [
                    {
                        "id": "0",
                        "improved_text": "Engineered Python REST APIs for internal workflows.",
                    }
                ]
            }
        )
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.raise_exc = raise_exc
        self.assert_no_open_tx_db = assert_no_open_tx_db
        self.calls: int = 0

    @property
    def provider_name(self) -> str:
        return "gemini"

    def is_configured(self) -> bool:
        return True

    def validate_configuration(self) -> None:
        return None

    def generate_text(self, request: AIGenerationRequest) -> AIGenerationResult:
        if self.assert_no_open_tx_db is not None:
            assert not self.assert_no_open_tx_db.in_transaction()
        self.calls += 1
        if self.raise_exc is not None:
            raise self.raise_exc
        is_bullets = "response_mime_type" in request.__dict__ and request.response_mime_type == "application/json"
        return AIGenerationResult(
            text=self.bullets_json if is_bullets else self.summary_text,
            provider="gemini",
            model="gemini-2.5-flash",
            input_tokens=self.input_tokens,
            output_tokens=self.output_tokens,
        )


def _sample_inputs():
    resume_text = (
        "Professional Summary\n"
        "Software engineer building backend web services.\n\n"
        "Technical Skills\n"
        "Python, FastAPI, PostgreSQL\n\n"
        "Work Experience\n"
        "Acme Corp — Developer (2022 - 2025)\n"
        "• Responsible for engineering Python REST APIs for internal workflows."
    )
    jd_text = "Required Skills: Python, FastAPI, Docker"
    resume = analyze_resume("resume-budget-1", resume_text, "candidate.pdf", page_count=1)
    jd = analyze_job_description(jd_text)
    match_res = match_resume_to_job(resume, jd)
    return resume, jd, match_res


# ---------------------------------------------------------------------------
# 1. Global daily Gemini request budget tests
# ---------------------------------------------------------------------------


def test_budget_reservations_for_summary_bullets_combined_none_and_insufficient(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify exact 1/1/2/0 budget reservations and transaction release before SDK calls."""
    engine, factory = _make_migrated_sqlite_factory(tmp_path, "reservations.db")
    monkeypatch.setattr(settings, "AI_DAILY_MAX_REQUESTS", 10)
    today = utc_now().date()

    try:
        resume, jd, match_res = _sample_inputs()

        # 1. Summary call reserves 1 slot and leaves no open DB transaction during SDK call.
        with factory() as db:
            stub_summary = _CountingStubProvider(assert_no_open_tx_db=db)
            summary = generate_professional_summary(
                resume_analysis=resume,
                job_description_analysis=jd,
                matching_result=match_res,
                ai_provider=stub_summary,
                db=db,
            )
            assert stub_summary.calls == 1
            assert summary.status == "rewritten"
            row = db.get(AiDailyUsage, today)
            assert row is not None and row.request_count == 1

        # 2. Bullet call reserves 1 additional slot (total 2).
        with factory() as db:
            stub_bullets = _CountingStubProvider(assert_no_open_tx_db=db)
            _, entries = tailor_resume(
                resume, jd, match_res, ai_provider=DisabledAIProvider(), db=db
            ), []
            # Use improve_experience_entries directly with fresh deterministic entries.
            from app.tailoring.schemas import TailoredBullet, TailoredExperienceEntry

            sample_entries = [
                TailoredExperienceEntry(
                    header="Acme Corp",
                    source_section="work_experience",
                    matched_jd_skills=["Python"],
                    bullets=[
                        TailoredBullet(
                            original_text="Responsible for engineering Python REST APIs for internal workflows.",
                            tailored_text="Engineered Python REST APIs for internal workflows.",
                            status="rewritten",
                            source_section="work_experience",
                            matched_jd_skills=["Python"],
                            change_explanation="Deterministic",
                            requires_user_review=True,
                        )
                    ],
                )
            ]
            status_val, improved = improve_experience_entries(
                sample_entries,
                job_description_analysis=jd,
                matching_result=match_res,
                ai_provider=stub_bullets,
                db=db,
            )
            assert stub_bullets.calls == 1
            assert status_val == "rewritten"
            assert improved[0].bullets[0].tailored_text == (
                "Engineered Python REST APIs for internal workflows."
            )
            db.expire_all()
            row = db.get(AiDailyUsage, today)
            assert row is not None and row.request_count == 2

        # 3. Combined tailor_resume reserves 2 slots (1 summary + 1 bullets -> total 4).
        with factory() as db:
            stub_both = _CountingStubProvider(assert_no_open_tx_db=db)
            tailored = tailor_resume(resume, jd, match_res, ai_provider=stub_both, db=db)
            assert stub_both.calls == 2
            assert tailored.review_required is True
            db.expire_all()
            row = db.get(AiDailyUsage, today)
            assert row is not None and row.request_count == 4

        # 4. AI_PROVIDER=none and insufficient evidence consume 0 additional slots (still 4).
        with factory() as db:
            tailor_resume(resume, jd, match_res, ai_provider=DisabledAIProvider(), db=db)
            empty_resume = analyze_resume("empty-id", "Available immediately.", "empty.pdf", 1)
            empty_match = match_resume_to_job(empty_resume, jd)
            stub_unused = _CountingStubProvider()
            empty_tailored = tailor_resume(
                empty_resume, jd, empty_match, ai_provider=stub_unused, db=db
            )
            assert stub_unused.calls == 0
            assert empty_tailored.summary.status == "insufficient_evidence"
            db.expire_all()
            row = db.get(AiDailyUsage, today)
            assert row is not None and row.request_count == 4
    finally:
        engine.dispose()


def test_daily_budget_exhaustion_blocks_gemini_and_falls_back_cleanly(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Block Gemini calls when daily quota is exhausted and retain clear deterministic output."""
    engine, factory = _make_migrated_sqlite_factory(tmp_path, "exhausted.db")
    monkeypatch.setattr(settings, "AI_DAILY_MAX_REQUESTS", 1)
    today = utc_now().date()

    try:
        resume, jd, match_res = _sample_inputs()
        with factory() as db:
            stub = _CountingStubProvider()
            # Summary uses slot #1; bullet sees quota exhausted (limit=1) -> 1 SDK call total.
            tailored = tailor_resume(resume, jd, match_res, ai_provider=stub, db=db)
            assert stub.calls == 1
            assert tailored.summary.tailored_text == stub.summary_text
            assert "daily budget was exhausted" in tailored.experience_entries[0].bullets[0].change_explanation.lower()

            # Subsequent call has zero slots left -> 0 additional SDK calls; summary also falls back.
            stub_second = _CountingStubProvider()
            fallback_tailored = tailor_resume(
                resume, jd, match_res, ai_provider=stub_second, db=db
            )
            assert stub_second.calls == 0
            assert fallback_tailored.summary.tailored_text is not None
            assert "daily budget was exhausted" in fallback_tailored.summary.change_explanation.lower()
            assert any("daily budget was exhausted" in exp.lower() for exp in fallback_tailored.change_explanations)
            assert fallback_tailored.review_required is True
            row = db.get(AiDailyUsage, today)
            assert row is not None and row.request_count == 1
    finally:
        engine.dispose()


def test_database_unavailable_or_error_blocks_gemini_and_never_bypasses_budget(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Never call Gemini when budget DB is missing or broken; fall back deterministically."""
    resume, jd, match_res = _sample_inputs()
    monkeypatch.setattr(db_session, "SessionLocal", None)

    # Case 1: Explicit db=None and omitted db when SessionLocal is None.
    for db_arg in (None,):
        stub = _CountingStubProvider()
        tailored = tailor_resume(resume, jd, match_res, ai_provider=stub, db=db_arg)
        assert stub.calls == 0
        assert "usage could not be verified" in tailored.summary.change_explanation.lower()
        assert any("usage could not be verified" in exp.lower() for exp in tailored.change_explanations)

    stub_unset = _CountingStubProvider()
    tailored_unset = tailor_resume(resume, jd, match_res, ai_provider=stub_unset)
    assert stub_unset.calls == 0
    assert "usage could not be verified" in tailored_unset.summary.change_explanation.lower()

    # Case 2: Underlying OperationalError while reserving quota.
    engine, factory = _make_migrated_sqlite_factory(tmp_path, "db_broken.db")
    try:
        with factory() as db:
            stub_err = _CountingStubProvider()
            with patch(
                "app.usage.ai_budget.reserve_daily_ai_request",
                side_effect=UsagePersistenceError(),
            ):
                tailored_err = tailor_resume(resume, jd, match_res, ai_provider=stub_err, db=db)
            assert stub_err.calls == 0
            assert "usage could not be verified" in tailored_err.summary.change_explanation.lower()
    finally:
        engine.dispose()


def test_concurrent_ai_requests_never_exceed_global_daily_budget(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ensure concurrent summary threads against one SQLite DB strictly honor AI_DAILY_MAX_REQUESTS."""
    engine, factory = _make_migrated_sqlite_factory(tmp_path, "concurrent_budget.db")
    monkeypatch.setattr(settings, "AI_DAILY_MAX_REQUESTS", 4)
    resume, jd, match_res = _sample_inputs()

    def _run_summary(_idx: int) -> bool:
        provider = _CountingStubProvider()
        with factory() as db:
            generate_professional_summary(
                resume_analysis=resume,
                job_description_analysis=jd,
                matching_result=match_res,
                ai_provider=provider,
                db=db,
            )
            return provider.calls == 1

    try:
        with ThreadPoolExecutor(max_workers=8) as pool:
            outcomes = list(pool.map(_run_summary, range(12)))

        assert outcomes.count(True) == 4
        assert outcomes.count(False) == 8
        with factory() as db:
            row = db.get(AiDailyUsage, utc_now().date())
            assert row is not None and row.request_count == 4
    finally:
        engine.dispose()


# ---------------------------------------------------------------------------
# 2. Token accounting & failure isolation tests
# ---------------------------------------------------------------------------


def test_token_accounting_accumulates_valid_ignores_missing_invalid_and_preserves_on_db_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Record Gemini usage_metadata tokens accurately and preserve generated text on DB errors."""
    engine, factory = _make_migrated_sqlite_factory(tmp_path, "token_accounting.db")
    monkeypatch.setattr(settings, "AI_DAILY_MAX_REQUESTS", 20)
    today = utc_now().date()
    resume, jd, match_res = _sample_inputs()

    try:
        # Mock genai.Client inside GeminiProvider to test real usage_metadata extraction.
        fake_responses = iter(
            [
                SimpleNamespace(
                    text="Software engineer skilled in Python and FastAPI web development.",
                    usage_metadata=SimpleNamespace(prompt_token_count=65, candidates_token_count=18),
                ),
                SimpleNamespace(
                    text="Software engineer skilled in Python and PostgreSQL services.",
                    usage_metadata=None,
                ),
                SimpleNamespace(
                    text="Software engineer building reliable Python web services.",
                    usage_metadata=SimpleNamespace(prompt_token_count=-5, candidates_token_count=True),
                ),
            ]
        )

        class _FakeModels:
            def generate_content(self, **_kwargs):
                return next(fake_responses)

        class _FakeClient:
            def __init__(self, **_kwargs) -> None:
                self.models = _FakeModels()

        provider = GeminiProvider(
            api_key=SecretStr("AIzaFakeKey12345"),
            model="gemini-2.5-flash",
            timeout_seconds=15.0,
        )

        with patch("app.ai.gemini_provider.genai.Client", _FakeClient), factory() as db:
            # Call 1: valid 65 + 18 tokens recorded.
            s1 = generate_professional_summary(
                resume_analysis=resume,
                job_description_analysis=jd,
                matching_result=match_res,
                ai_provider=provider,
                db=db,
            )
            assert s1.status == "rewritten"
            db.expire_all()
            row = db.get(AiDailyUsage, today)
            assert row is not None and (row.request_count, row.input_tokens, row.output_tokens) == (1, 65, 18)

            # Call 2: missing usage_metadata -> counters unchanged (no invented counts).
            generate_professional_summary(
                resume_analysis=resume,
                job_description_analysis=jd,
                matching_result=match_res,
                ai_provider=provider,
                db=db,
            )
            db.expire_all()
            row = db.get(AiDailyUsage, today)
            assert row is not None and (row.request_count, row.input_tokens, row.output_tokens) == (2, 65, 18)

            # Call 3: invalid negative/bool counts -> ignored, counters unchanged.
            generate_professional_summary(
                resume_analysis=resume,
                job_description_analysis=jd,
                matching_result=match_res,
                ai_provider=provider,
                db=db,
            )
            db.expire_all()
            row = db.get(AiDailyUsage, today)
            assert row is not None and (row.request_count, row.input_tokens, row.output_tokens) == (3, 65, 18)

        # Call 4: Token-recording failure preserves generated result and never calls Gemini twice.
        with factory() as db:
            stub_fail_token = _CountingStubProvider(input_tokens=50, output_tokens=20)
            with patch(
                "app.usage.ai_budget.record_ai_token_usage",
                side_effect=UsagePersistenceError(),
            ):
                res_preserved = generate_professional_summary(
                    resume_analysis=resume,
                    job_description_analysis=jd,
                    matching_result=match_res,
                    ai_provider=stub_fail_token,
                    db=db,
                )
            assert stub_fail_token.calls == 1
            assert res_preserved.tailored_text == stub_fail_token.summary_text
            # Verify no retry on provider error and no refund of reservation.
            stub_error = _CountingStubProvider(raise_exc=AIServiceError("upstream 502", provider="gemini"))
            generate_professional_summary(
                resume_analysis=resume,
                job_description_analysis=jd,
                matching_result=match_res,
                ai_provider=stub_error,
                db=db,
            )
            assert stub_error.calls == 1
            db.expire_all()
            row = db.get(AiDailyUsage, today)
            assert row is not None and row.request_count == 5
    finally:
        engine.dispose()


# ---------------------------------------------------------------------------
# 3. Cache key composition, TTL, failure handling, rate-limit order & regression
# ---------------------------------------------------------------------------


def test_cache_key_distinguishes_content_jd_model_and_prompt_version() -> None:
    """Verify SHA-256 cache keys isolate all required axes without storing raw text."""
    base = build_tailor_cache_key(
        resume_id="11111111-1111-4111-8111-111111111111",
        job_description_text="Required: Python, FastAPI",
        ai_provider="gemini",
        model="gemini-2.5-flash",
        resume_content_fingerprint="a" * 64,
        prompt_version="v1",
    )
    same_normalized_jd = build_tailor_cache_key(
        resume_id="11111111-1111-4111-8111-111111111111",
        job_description_text="Required:   Python,\n  FastAPI  ",
        ai_provider="GEMINI",
        model="gemini-2.5-flash",
        resume_content_fingerprint="a" * 64,
        prompt_version="v1",
    )
    diff_content = build_tailor_cache_key(
        resume_id="11111111-1111-4111-8111-111111111111",
        job_description_text="Required: Python, FastAPI",
        ai_provider="gemini",
        model="gemini-2.5-flash",
        resume_content_fingerprint="b" * 64,
        prompt_version="v1",
    )
    diff_jd = build_tailor_cache_key(
        resume_id="11111111-1111-4111-8111-111111111111",
        job_description_text="Required: Python, Django",
        ai_provider="gemini",
        model="gemini-2.5-flash",
        resume_content_fingerprint="a" * 64,
        prompt_version="v1",
    )
    diff_model = build_tailor_cache_key(
        resume_id="11111111-1111-4111-8111-111111111111",
        job_description_text="Required: Python, FastAPI",
        ai_provider="gemini",
        model="gemini-2.5-pro",
        resume_content_fingerprint="a" * 64,
        prompt_version="v1",
    )
    diff_version = build_tailor_cache_key(
        resume_id="11111111-1111-4111-8111-111111111111",
        job_description_text="Required: Python, FastAPI",
        ai_provider="gemini",
        model="gemini-2.5-flash",
        resume_content_fingerprint="a" * 64,
        prompt_version="v2",
    )

    assert len(base) == 64
    assert "Python" not in base and "FastAPI" not in base
    assert base == same_normalized_jd
    assert len({base, diff_content, diff_jd, diff_model, diff_version}) == 5


def test_tailor_endpoint_caching_ttl_rate_limit_order_and_invalid_skip(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify full endpoint caching lifecycle, expiration, rate-limit precedence, and invalid-skip."""
    engine, factory = _make_migrated_sqlite_factory(tmp_path, "endpoint_cache.db")
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    call_counter = {"count": 0}
    outcomes = iter(
        [
            "Backend engineer skilled in Python and FastAPI APIs.",
            json.dumps({"bullets": [{"id": "0", "improved_text": "Engineered Python REST APIs for reporting."}]}),
            # After expiry -> regenerated:
            "Software developer experienced with Python and FastAPI services.",
            json.dumps({"bullets": [{"id": "0", "improved_text": "Developed Python REST APIs for reporting."}]}),
            # Fabricated/failing responses -> must NOT be cached:
            "Software developer with Kubernetes and Python experience.",
            "{bad-json",
        ]
    )

    class _FakeModels:
        def generate_content(self, **_kwargs):
            call_counter["count"] += 1
            return SimpleNamespace(
                text=next(outcomes),
                usage_metadata=SimpleNamespace(prompt_token_count=30, candidates_token_count=10),
            )

    class _FakeClient:
        def __init__(self, **_kwargs) -> None:
            self.models = _FakeModels()

    resume_registry.clear()
    app.dependency_overrides[get_upload_dir] = lambda: upload_dir
    monkeypatch.setattr("app.ai.gemini_provider.genai.Client", _FakeClient)
    monkeypatch.setattr(settings, "AI_PROVIDER", "gemini")
    monkeypatch.setattr(settings, "GEMINI_API_KEY", SecretStr("AIzaRouteCacheKey123"))
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True)
    monkeypatch.setattr(settings, "RATE_LIMIT_API_PER_IP_PER_MINUTE", 20)
    monkeypatch.setattr(settings, "RATE_LIMIT_AI_PER_IP_PER_HOUR", 4)
    monkeypatch.setattr(settings, "RATE_LIMIT_AI_PER_IP_PER_DAY", 10)
    monkeypatch.setattr(settings, "AI_DAILY_MAX_REQUESTS", 10)
    monkeypatch.setattr(settings, "AI_TAILOR_CACHE_TTL_SECONDS", 3600)

    try:
        with patch("app.db.session.SessionLocal", factory), TestClient(
            app, client=("198.51.100.70", 50000)
        ) as client:
            pdf_text = (
                "Professional Summary\nSoftware engineer.\n\n"
                "Technical Skills\nPython, FastAPI\n\n"
                "Work Experience\nAcme Corp\n• Responsible for engineering Python REST APIs for reporting."
            )
            up_resp = client.post(
                "/api/v1/resumes/upload",
                files={"file": ("cache_test.pdf", _build_pdf_bytes(pdf_text), "application/pdf")},
            )
            assert up_resp.status_code == 201
            resume_id = up_resp.json()["data"]["resume_id"]
            jd_payload = {"job_description_text": "Required Skills: Python, FastAPI, Kubernetes"}

            # 1. First request invokes Gemini twice (summary + bullets) and caches validated output.
            r1 = client.post(f"/api/v1/resumes/{resume_id}/tailor", json=jd_payload)
            assert r1.status_code == 200
            assert call_counter["count"] == 2
            d1 = r1.json()["data"]
            assert d1["review_required"] is True
            assert d1["review_status"] == "pending_user_review"
            assert "Kubernetes" in d1["skills"]["excluded_missing_jd_skills"]

            # 2. Second identical request hits cache -> 0 new Gemini calls, still consumes rate limit.
            r2 = client.post(f"/api/v1/resumes/{resume_id}/tailor", json=jd_payload)
            assert r2.status_code == 200
            assert call_counter["count"] == 2
            assert r2.json()["data"] == d1

            with factory() as db:
                assert db.query(AiTailorCache).count() == 1
                rl_rows = {
                    row.scope: row.request_count
                    for row in db.query(ApiRateLimitCounter).all()
                }
                assert rl_rows["ai_tailor_hourly"] == 2

            # 3. Expire cache entry -> third request bypasses expired entry and calls Gemini.
            with factory() as db:
                for row in db.query(AiTailorCache).all():
                    row.expires_at = utc_now() - timedelta(seconds=10)
                db.commit()

            r3 = client.post(f"/api/v1/resumes/{resume_id}/tailor", json=jd_payload)
            assert r3.status_code == 200
            assert call_counter["count"] == 4
            assert r3.json()["data"]["summary"]["tailored_text"] == (
                "Software developer experienced with Python and FastAPI services."
            )

            # 4. Simulate cache read/write failure & invalid AI responses -> not cached, no crash.
            # Wipe cache first, then call with failing cache lookup but valid budget.
            with factory() as db:
                db.query(AiTailorCache).delete()
                db.commit()

            with patch(
                "app.api.v1.endpoints.resume_tailoring.get_cached_tailoring",
                side_effect=UsagePersistenceError(),
            ):
                r4 = client.post(f"/api/v1/resumes/{resume_id}/tailor", json=jd_payload)
            assert r4.status_code == 200
            # Call #5 (rejected Kubernetes summary + {bad-json bullets) -> must NOT cache!
            with factory() as db:
                assert db.query(AiTailorCache).count() == 0

            # 4b. When BOTH cache read AND budget DB fail, endpoint still falls back safely without Gemini calls.
            calls_before = call_counter["count"]
            with (
                patch(
                    "app.api.v1.endpoints.resume_tailoring.get_cached_tailoring",
                    side_effect=UsagePersistenceError(),
                ),
                patch(
                    "app.usage.ai_budget.reserve_daily_ai_request",
                    side_effect=UsagePersistenceError(),
                ),
            ):
                # Temporarily bump hourly rate limit so request reaches endpoint cleanly.
                monkeypatch.setattr(settings, "RATE_LIMIT_AI_PER_IP_PER_HOUR", 10)
                r4_fallback = client.post(f"/api/v1/resumes/{resume_id}/tailor", json=jd_payload)
                monkeypatch.setattr(settings, "RATE_LIMIT_AI_PER_IP_PER_HOUR", 4)
            assert r4_fallback.status_code == 200
            assert call_counter["count"] == calls_before
            assert "usage could not be verified" in r4_fallback.json()["data"]["summary"]["change_explanation"].lower()

            # 5. 6th tailor request hits per-IP hourly rate limit (limit=4 <= count=5) even BEFORE cache lookup!
            r5_limited = client.post(f"/api/v1/resumes/{resume_id}/tailor", json=jd_payload)
            assert r5_limited.status_code == 429

        # Regression: deterministic ATS score & matching unchanged before/after Step 5.
        resume_parsed, jd_parsed, det_match = _sample_inputs()
        ats = calculate_ats_score(resume_parsed, jd_parsed, det_match)
        assert ats.overall_score > 0
        assert "Docker" in [s.name for s in det_match.missing_skills]
    finally:
        app.dependency_overrides.clear()
        resume_registry.clear()
        engine.dispose()
