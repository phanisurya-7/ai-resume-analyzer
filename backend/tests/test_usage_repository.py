from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from pydantic import ValidationError
import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.db.base import Base, utc_now
from app.models.usage import AiDailyUsage, AiTailorCache, ApiRateLimitCounter
from app.tailoring.schemas import (
    PreservedSectionItem,
    TailoredResumeData,
    TailoredSkillsSection,
    TailoredSummary,
)
from app.usage import (
    UsagePersistenceError,
    build_tailor_cache_key,
    get_cached_tailoring,
    increment_rate_limit_counter,
    prune_expired_rate_limit_counters,
    prune_expired_tailor_cache,
    record_ai_token_usage,
    reserve_daily_ai_request,
    set_cached_tailoring,
)


def _make_migrated_sqlite_session_factory(tmp_path: Path, name: str = "usage_test.db"):
    db_path = tmp_path / name
    db_url = f"sqlite:///{db_path.as_posix()}"
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")

    from app.db.session import build_engine

    engine = build_engine(db_url)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    return db_path, db_url, alembic_cfg, engine, factory


def _sample_tailored_data(resume_id: str = "11111111-1111-4111-8111-111111111111") -> TailoredResumeData:
    return TailoredResumeData(
        resume_id=resume_id,
        filename="candidate.pdf",
        review_required=True,
        review_status="pending_user_review",
        summary=TailoredSummary(
            original_text="Software developer.",
            tailored_text="Software developer experienced in Python and FastAPI.",
            status="rewritten",
            source_sections=["professional_summary", "technical_skills"],
            change_explanation="Tailored summary with verified resume facts.",
            requires_user_review=True,
        ),
        skills=TailoredSkillsSection(
            prioritized_technical_skills=[],
            prioritized_soft_skills=[],
            excluded_missing_jd_skills=["Docker"],
            status="retained",
            source_sections=["technical_skills"],
            change_explanation="Missing JD skills kept excluded.",
            requires_user_review=True,
        ),
        experience_status="retained",
        experience_entries=[],
        projects_status="insufficient_evidence",
        projects=[],
        education=PreservedSectionItem(
            section_name="education",
            original_content="B.S. Computer Science",
            tailored_content="B.S. Computer Science",
            status="retained",
            source_section="education",
            change_explanation="Preserved verbatim.",
            requires_user_review=True,
        ),
        certifications=PreservedSectionItem(
            section_name="certifications",
            original_content=None,
            tailored_content=None,
            status="insufficient_evidence",
            source_section=None,
            change_explanation="No certifications detected.",
            requires_user_review=True,
        ),
        change_explanations=["Summary (rewritten): Tailored."],
        source_evidence_sections=["professional_summary", "technical_skills"],
        disclaimer="Review required.",
    )


def test_usage_settings_defaults_and_validation() -> None:
    """Verify AI daily limit and cache TTL configuration defaults and validation."""
    cfg = Settings(_env_file=None)
    assert cfg.AI_DAILY_MAX_REQUESTS == 50
    assert cfg.AI_TAILOR_CACHE_TTL_SECONDS == 3600

    for bad_kwargs in (
        {"AI_DAILY_MAX_REQUESTS": 0},
        {"AI_DAILY_MAX_REQUESTS": -5},
        {"AI_TAILOR_CACHE_TTL_SECONDS": 0},
        {"AI_TAILOR_CACHE_TTL_SECONDS": -1},
    ):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, **bad_kwargs)


def test_alembic_upgrade_downgrade_and_reupgrade_on_disposable_db(tmp_path: Path) -> None:
    """Verify migration 0002 upgrades, reports current, downgrades cleanly, and re-upgrades."""
    db_path = tmp_path / "migration_cycle.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)

    command.upgrade(alembic_cfg, "head")
    script = ScriptDirectory.from_config(alembic_cfg)
    assert script.get_current_head() == "0002_usage_tracking_cache"

    eng = create_engine(db_url)
    try:
        with eng.connect() as conn:
            version_num = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
            assert version_num == "0002_usage_tracking_cache"
        tables_at_head = set(inspect(eng).get_table_names())
        assert {
            "resume_documents",
            "resume_versions",
            "api_rate_limit_counters",
            "ai_daily_usage",
            "ai_tailor_cache",
        }.issubset(tables_at_head)
    finally:
        eng.dispose()

    command.downgrade(alembic_cfg, "0001_resume_versions")
    eng_down = create_engine(db_url)
    try:
        with eng_down.connect() as conn:
            version_down = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
            assert version_down == "0001_resume_versions"
        tables_down = set(inspect(eng_down).get_table_names())
        assert "resume_documents" in tables_down
        assert "resume_versions" in tables_down
        assert "api_rate_limit_counters" not in tables_down
        assert "ai_daily_usage" not in tables_down
        assert "ai_tailor_cache" not in tables_down
    finally:
        eng_down.dispose()

    command.upgrade(alembic_cfg, "head")
    eng_reup = create_engine(db_url)
    try:
        assert "ai_daily_usage" in set(inspect(eng_reup).get_table_names())
    finally:
        eng_reup.dispose()


def test_model_constraints_reject_negative_counts_and_bad_cache_keys(tmp_path: Path) -> None:
    """Verify check and unique constraints on ORM tables in SQLite."""
    _p, _u, _c, engine, factory = _make_migrated_sqlite_session_factory(tmp_path, "constraints.db")
    try:
        with factory() as db:
            db.add(
                AiDailyUsage(
                    usage_date=date(2026, 12, 4),
                    request_count=-1,
                    input_tokens=0,
                    output_tokens=0,
                )
            )
            with pytest.raises(IntegrityError):
                db.commit()
            db.rollback()

            db.add(
                AiTailorCache(
                    cache_key="too-short",
                    payload_json={},
                    expires_at=utc_now() + timedelta(minutes=10),
                )
            )
            with pytest.raises(IntegrityError):
                db.commit()
            db.rollback()

            now = utc_now()
            db.add(
                ApiRateLimitCounter(
                    scope="upload",
                    subject_hash="a" * 64,
                    window_key="2026-12-04",
                    request_count=1,
                    expires_at=now + timedelta(hours=1),
                )
            )
            db.commit()
            db.add(
                ApiRateLimitCounter(
                    scope="upload",
                    subject_hash="a" * 64,
                    window_key="2026-12-04",
                    request_count=1,
                    expires_at=now + timedelta(hours=1),
                )
            )
            with pytest.raises(IntegrityError):
                db.commit()
            db.rollback()
    finally:
        engine.dispose()


def test_atomic_rate_limit_increments(tmp_path: Path) -> None:
    """Verify atomic window counter allows up to limit and denies beyond limit."""
    _p, _u, _c, engine, factory = _make_migrated_sqlite_session_factory(tmp_path, "rate_limit.db")
    try:
        expires = utc_now() + timedelta(hours=1)
        with factory() as db:
            r1 = increment_rate_limit_counter(
                db,
                scope="upload",
                subject_hash="b" * 64,
                window_key="2026-12-04T12",
                limit=3,
                expires_at=expires,
            )
            r2 = increment_rate_limit_counter(
                db,
                scope="upload",
                subject_hash="b" * 64,
                window_key="2026-12-04T12",
                limit=3,
                expires_at=expires,
            )
            r3 = increment_rate_limit_counter(
                db,
                scope="upload",
                subject_hash="b" * 64,
                window_key="2026-12-04T12",
                limit=3,
                expires_at=expires,
            )
            r4 = increment_rate_limit_counter(
                db,
                scope="upload",
                subject_hash="b" * 64,
                window_key="2026-12-04T12",
                limit=3,
                expires_at=expires,
            )
            r_other_scope = increment_rate_limit_counter(
                db,
                scope="ai_tailor",
                subject_hash="b" * 64,
                window_key="2026-12-04T12",
                limit=3,
                expires_at=expires,
            )

        assert (r1.allowed, r1.current_count, r1.remaining) == (True, 1, 2)
        assert (r2.allowed, r2.current_count, r2.remaining) == (True, 2, 1)
        assert (r3.allowed, r3.current_count, r3.remaining) == (True, 3, 0)
        assert (r4.allowed, r4.current_count, r4.remaining) == (False, 3, 0)
        assert (r_other_scope.allowed, r_other_scope.current_count) == (True, 1)
    finally:
        engine.dispose()


def test_concurrent_daily_ai_reservations_never_exceed_limit(tmp_path: Path) -> None:
    """Verify parallel threads racing against a daily cap never exceed the configured limit."""
    _p, _u, _c, engine, factory = _make_migrated_sqlite_session_factory(tmp_path, "concurrency.db")
    target_day = date(2026, 12, 4)
    limit = 5
    workers = 20

    def _try_reserve(_idx: int) -> bool:
        with factory() as db:
            res = reserve_daily_ai_request(
                db,
                daily_limit=limit,
                usage_date=target_day,
                requests_to_reserve=1,
            )
            return res.reserved

    try:
        with ThreadPoolExecutor(max_workers=8) as pool:
            outcomes = list(pool.map(_try_reserve, range(workers)))

        assert outcomes.count(True) == limit
        assert outcomes.count(False) == workers - limit

        with factory() as db:
            row = db.get(AiDailyUsage, target_day)
            assert row is not None
            assert row.request_count == limit
    finally:
        engine.dispose()


def test_token_usage_accumulation_and_missing_metadata(tmp_path: Path) -> None:
    """Verify valid token usage accumulates while missing metadata never invents counts."""
    _p, _u, _c, engine, factory = _make_migrated_sqlite_session_factory(tmp_path, "tokens.db")
    target_day = date(2026, 12, 4)
    try:
        with factory() as db:
            res = reserve_daily_ai_request(db, daily_limit=10, usage_date=target_day)
            assert res.reserved is True

            # Missing metadata leaves counters at 0.
            record_ai_token_usage(db, usage_date=target_day, input_tokens=None, output_tokens=None)
            row = db.get(AiDailyUsage, target_day)
            assert row is not None
            assert (row.request_count, row.input_tokens, row.output_tokens) == (1, 0, 0)

            # Accumulate two responses without touching request_count.
            record_ai_token_usage(db, usage_date=target_day, input_tokens=120, output_tokens=45)
            record_ai_token_usage(db, usage_date=target_day, input_tokens=80, output_tokens=30)
            # Negative / boolean inputs ignored safely.
            record_ai_token_usage(
                db,
                usage_date=target_day,
                input_tokens=-10,
                output_tokens=True,  # type: ignore[arg-type]
            )

            db.expire_all()
            updated = db.get(AiDailyUsage, target_day)
            assert updated is not None
            assert updated.request_count == 1
            assert updated.input_tokens == 200
            assert updated.output_tokens == 75
    finally:
        engine.dispose()


def test_tailor_cache_set_get_expiration_and_pruning(tmp_path: Path) -> None:
    """Verify SHA-256 cache persistence, expiration enforcement, and expired-row pruning."""
    _p, _u, _c, engine, factory = _make_migrated_sqlite_session_factory(tmp_path, "cache.db")
    try:
        raw_jd = "Required: Python, FastAPI, Docker"
        key = build_tailor_cache_key(
            resume_id="11111111-1111-4111-8111-111111111111",
            job_description_text=raw_jd,
            ai_provider="gemini",
            model="gemini-2.5-flash",
        )
        assert len(key) == 64
        assert "Docker" not in key and "Python" not in key

        payload = _sample_tailored_data()
        with factory() as db:
            set_cached_tailoring(db, cache_key=key, payload=payload, ttl_seconds=3600)
            loaded = get_cached_tailoring(db, cache_key=key)
            assert loaded is not None
            assert loaded.summary.tailored_text == payload.summary.tailored_text
            assert loaded.skills.excluded_missing_jd_skills == ["Docker"]

            # Expired lookup must return None.
            future_time = utc_now() + timedelta(seconds=3601)
            assert get_cached_tailoring(db, cache_key=key, now=future_time) is None

            # Create an active + expired rate limit counter and verify selective pruning.
            past = utc_now() - timedelta(minutes=5)
            future = utc_now() + timedelta(minutes=30)
            increment_rate_limit_counter(
                db,
                scope="upload",
                subject_hash="c" * 64,
                window_key="expired",
                limit=5,
                expires_at=past,
            )
            increment_rate_limit_counter(
                db,
                scope="upload",
                subject_hash="c" * 64,
                window_key="active",
                limit=5,
                expires_at=future,
            )

            deleted_rl = prune_expired_rate_limit_counters(db)
            assert deleted_rl == 1
            remaining_rl = db.query(ApiRateLimitCounter).all()
            assert [r.window_key for r in remaining_rl] == ["active"]

            deleted_cache = prune_expired_tailor_cache(db, now=future_time)
            assert deleted_cache == 1
            assert db.get(AiTailorCache, key) is None
    finally:
        engine.dispose()


def test_database_failure_never_reports_successful_reservation(tmp_path: Path) -> None:
    """Verify missing or failing database raises UsagePersistenceError safely."""
    with pytest.raises(UsagePersistenceError) as missing_exc:
        reserve_daily_ai_request(None, daily_limit=10)
    assert missing_exc.value.status_code == 503

    _p, _u, _c, engine, factory = _make_migrated_sqlite_session_factory(tmp_path, "db_error.db")
    try:
        with factory() as db:
            with patch.object(
                db,
                "scalar",
                side_effect=OperationalError("stmt", {}, Exception("connection lost")),
            ):
                with pytest.raises(UsagePersistenceError) as op_exc:
                    reserve_daily_ai_request(db, daily_limit=10)
                assert op_exc.value.status_code == 503
    finally:
        engine.dispose()


def test_postgresql_dialect_sql_compilation() -> None:
    """Verify PostgreSQL ON CONFLICT statements and JSONB metadata compile cleanly."""
    pg_dialect = postgresql.dialect()
    stmt = (
        pg_insert(AiDailyUsage)
        .values(
            usage_date=date(2026, 12, 4),
            request_count=1,
            input_tokens=0,
            output_tokens=0,
            updated_at=utc_now(),
        )
        .on_conflict_do_update(
            index_elements=["usage_date"],
            set_={"request_count": AiDailyUsage.request_count + 1},
            where=(AiDailyUsage.request_count + 1 <= 50),
        )
        .returning(AiDailyUsage.request_count)
    )
    compiled = str(stmt.compile(dialect=pg_dialect))
    assert "ON CONFLICT (usage_date) DO UPDATE" in compiled
    assert "RETURNING ai_daily_usage.request_count" in compiled

    cache_col_type = Base.metadata.tables["ai_tailor_cache"].c.payload_json.type
    assert "JSONB" in cache_col_type.compile(dialect=pg_dialect)
