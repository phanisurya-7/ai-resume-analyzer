"""Tests for Step 6: Configurable PDF retention, safe stale-upload & usage cleanup, and CLI."""

from datetime import date, timedelta
import json
import os
from pathlib import Path
from unittest.mock import patch
import uuid

from alembic import command
from alembic.config import Config
from pydantic import ValidationError
import pytest
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings
from app.db.base import utc_now
import app.db.session as db_session
from app.models.resume import ResumeDocument, ResumeVersion
from app.models.usage import AiDailyUsage, AiTailorCache, ApiRateLimitCounter
from app.usage import (
    UsagePersistenceError,
    cleanup_expired_usage_records,
    cleanup_stale_uploads,
    run_maintenance_cleanup,
)
from app.usage.cleanup_cli import main as cleanup_cli_main


def _make_migrated_sqlite_factory(tmp_path: Path, name: str = "cleanup_test.db"):
    db_path = tmp_path / name
    db_url = f"sqlite:///{db_path.as_posix()}"
    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")

    engine = db_session.build_engine(db_url)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    return engine, factory


def _write_pdf_with_age(
    path: Path,
    *,
    content: bytes = b"%PDF-1.4\n%test\n",
    age_days: int,
    now_ts: float,
) -> None:
    path.write_bytes(content)
    target_ts = now_ts - (age_days * 86400)
    os.utime(path, (target_ts, target_ts))


def _insert_resume_doc(
    db,
    *,
    filename: str,
    with_version: bool = False,
) -> ResumeDocument:
    now = utc_now()
    doc_id = uuid.uuid4()
    stored_name = filename
    doc = ResumeDocument(
        id=doc_id,
        original_filename="candidate.pdf",
        stored_filename=stored_name,
        file_size=128,
        content_type="application/pdf",
        status="uploaded",
        next_version_number=2 if with_version else 1,
        created_at=now,
        updated_at=now,
    )
    db.add(doc)
    if with_version:
        db.add(
            ResumeVersion(
                id=uuid.uuid4(),
                resume_document_id=doc_id,
                version_number=1,
                tailored_content={"summary": "Saved snapshot", "technical_skills": ["Python"]},
                review_status="approved_by_user",
                created_at=now,
                updated_at=now,
            )
        )
    db.commit()
    return doc


# ---------------------------------------------------------------------------
# 1. Configuration validation
# ---------------------------------------------------------------------------


def test_pdf_retention_days_defaults_to_zero_and_validates_non_negative() -> None:
    """Default PDF_RETENTION_DAYS=0 disables deletion and rejects negative/boolean values."""
    default_cfg = Settings(_env_file=None)
    assert default_cfg.PDF_RETENTION_DAYS == 0

    enabled_cfg = Settings(_env_file=None, PDF_RETENTION_DAYS=30)
    assert enabled_cfg.PDF_RETENTION_DAYS == 30

    with pytest.raises(ValidationError, match="PDF_RETENTION_DAYS"):
        Settings(_env_file=None, PDF_RETENTION_DAYS=-1)

    with pytest.raises(ValidationError):
        Settings(_env_file=None, PDF_RETENTION_DAYS=True)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# 2. Stale PDF retention, version preservation, orphan handling, dry-run & safety
# ---------------------------------------------------------------------------


def test_retention_zero_disables_pdf_deletion(tmp_path: Path) -> None:
    """Retention=0 performs zero deletions even when old abandoned or orphaned PDFs exist."""
    engine, factory = _make_migrated_sqlite_factory(tmp_path, "ret_zero.db")
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    now = utc_now()

    try:
        old_doc_file = upload_dir / "old_abandoned.pdf"
        _write_pdf_with_age(old_doc_file, age_days=90, now_ts=now.timestamp())
        old_orphan = upload_dir / "old_orphan.pdf"
        _write_pdf_with_age(old_orphan, age_days=90, now_ts=now.timestamp())

        with factory() as db:
            _insert_resume_doc(db, filename="old_abandoned.pdf", with_version=False)
            summary = cleanup_stale_uploads(db, upload_dir, retention_days=0, dry_run=False, now=now)

        assert summary.retention_days == 0
        assert summary.examined == 0
        assert summary.deleted == 0
        assert old_doc_file.exists()
        assert old_orphan.exists()
    finally:
        engine.dispose()


def test_stale_upload_cleanup_rules_dry_run_orphans_and_idempotency(tmp_path: Path) -> None:
    """Prune old abandoned/orphan PDFs while preserving versioned, recent, missing, and DB rows."""
    engine, factory = _make_migrated_sqlite_factory(tmp_path, "stale_rules.db")
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    now = utc_now()
    now_ts = now.timestamp()

    try:
        old_abandoned = upload_dir / "old_abandoned.pdf"
        recent_abandoned = upload_dir / "recent_abandoned.pdf"
        old_versioned = upload_dir / "old_versioned.pdf"
        old_orphan = upload_dir / "old_orphan.pdf"
        recent_orphan = upload_dir / "recent_orphan.pdf"
        non_pdf = upload_dir / "notes.txt"

        _write_pdf_with_age(old_abandoned, age_days=45, now_ts=now_ts)
        _write_pdf_with_age(recent_abandoned, age_days=5, now_ts=now_ts)
        _write_pdf_with_age(old_versioned, age_days=90, now_ts=now_ts)
        _write_pdf_with_age(old_orphan, age_days=60, now_ts=now_ts)
        _write_pdf_with_age(recent_orphan, age_days=3, now_ts=now_ts)
        non_pdf.write_text("do not touch", encoding="utf-8")

        with factory() as db:
            _insert_resume_doc(db, filename="old_abandoned.pdf", with_version=False)
            _insert_resume_doc(db, filename="recent_abandoned.pdf", with_version=False)
            doc_ver = _insert_resume_doc(db, filename="old_versioned.pdf", with_version=True)
            _insert_resume_doc(db, filename="already_missing.pdf", with_version=False)

            # Dry run reports what would be removed without deleting anything.
            dry_summary = cleanup_stale_uploads(
                db,
                upload_dir,
                retention_days=30,
                dry_run=True,
                now=now,
            )
            assert dry_summary.dry_run is True
            assert dry_summary.examined == 5
            assert dry_summary.eligible == 2  # old_abandoned + old_orphan
            assert dry_summary.deleted == 0
            assert dry_summary.skipped == 3  # old_versioned + recent_abandoned + recent_orphan
            assert dry_summary.orphaned_examined == 2
            assert dry_summary.orphaned_eligible == 1
            assert dry_summary.orphaned_deleted == 0
            assert dry_summary.preserved_with_versions == 1
            assert dry_summary.preserved_recent == 2
            assert dry_summary.missing_from_disk == 1
            assert old_abandoned.exists() and old_orphan.exists()

            # Real execution removes ONLY old_abandoned and old_orphan; preserves DB rows & versions.
            real_summary = cleanup_stale_uploads(
                db,
                upload_dir,
                retention_days=30,
                dry_run=False,
                now=now,
            )
            assert real_summary.dry_run is False
            assert real_summary.examined == 5
            assert real_summary.eligible == 2
            assert real_summary.deleted == 2
            assert real_summary.orphaned_eligible == 1
            assert real_summary.orphaned_deleted == 1
            assert real_summary.preserved_with_versions == 1
            assert real_summary.preserved_recent == 2
            assert real_summary.missing_from_disk == 1
            assert real_summary.failed == 0

            assert not old_abandoned.exists()
            assert not old_orphan.exists()
            assert old_versioned.exists()
            assert recent_abandoned.exists()
            assert recent_orphan.exists()
            assert non_pdf.exists()

            # Database rows (4 ResumeDocument, 1 ResumeVersion) remain completely untouched.
            assert db.query(ResumeDocument).count() == 4
            assert db.query(ResumeVersion).count() == 1
            assert db.get(ResumeDocument, doc_ver.id) is not None

            # Repeated run is safe and deletes nothing further.
            repeat_summary = cleanup_stale_uploads(
                db,
                upload_dir,
                retention_days=30,
                dry_run=False,
                now=now,
            )
            assert repeat_summary.examined == 3
            assert repeat_summary.eligible == 0
            assert repeat_summary.deleted == 0
            assert repeat_summary.missing_from_disk == 2
    finally:
        engine.dispose()


def test_symlink_traversal_and_filesystem_error_safety(tmp_path: Path) -> None:
    """Reject symlinks/path traversal and record filesystem unlink errors without crashing."""
    engine, factory = _make_migrated_sqlite_factory(tmp_path, "safety.db")
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    outside_target = tmp_path / "outside_secret.pdf"
    now = utc_now()
    now_ts = now.timestamp()
    _write_pdf_with_age(outside_target, age_days=90, now_ts=now_ts)

    # Create symlink if OS privileges permit (Windows dev mode vs CI); test traversal DB entry regardless.
    symlink_path = upload_dir / "link_escape.pdf"
    symlink_created = False
    try:
        os.symlink(outside_target, symlink_path)
        symlink_created = True
    except (OSError, NotImplementedError):
        symlink_created = False

    failing_old_pdf = upload_dir / "cannot_delete.pdf"
    _write_pdf_with_age(failing_old_pdf, age_days=60, now_ts=now_ts)

    try:
        with factory() as db:
            # Malicious traversal filename in DB must never delete outside_target.
            _insert_resume_doc(db, filename="../outside_secret.pdf", with_version=False)
            _insert_resume_doc(db, filename="cannot_delete.pdf", with_version=False)

            with patch.object(Path, "unlink", side_effect=PermissionError("locked by process")):
                summary = cleanup_stale_uploads(
                    db,
                    upload_dir,
                    retention_days=30,
                    dry_run=False,
                    now=now,
                )

        assert outside_target.exists()
        assert failing_old_pdf.exists()
        if symlink_created:
            assert symlink_path.is_symlink()
            assert summary.unsafe_rejected >= 1
            assert summary.failed >= 2
        else:
            assert summary.failed == 1
        assert summary.deleted == 0
    finally:
        engine.dispose()


# ---------------------------------------------------------------------------
# 3. Expired usage cleanup, daily AI history preservation, CLI & DB failures
# ---------------------------------------------------------------------------


def test_expired_usage_cleanup_prunes_expired_and_preserves_daily_history(tmp_path: Path) -> None:
    """Prune expired rate-limit & cache rows repeatedly while leaving AiDailyUsage untouched."""
    engine, factory = _make_migrated_sqlite_factory(tmp_path, "usage_prune.db")
    now = utc_now()
    past = now - timedelta(minutes=10)
    future = now + timedelta(minutes=30)

    try:
        with factory() as db:
            db.add_all(
                [
                    ApiRateLimitCounter(
                        scope="api_general",
                        subject_hash="a" * 64,
                        window_key="expired_win",
                        request_count=5,
                        expires_at=past,
                        created_at=past,
                        updated_at=past,
                    ),
                    ApiRateLimitCounter(
                        scope="api_general",
                        subject_hash="b" * 64,
                        window_key="active_win",
                        request_count=2,
                        expires_at=future,
                        created_at=now,
                        updated_at=now,
                    ),
                    AiTailorCache(
                        cache_key="c" * 64,
                        payload_json={"ok": False},
                        expires_at=past,
                        created_at=past,
                    ),
                    AiTailorCache(
                        cache_key="d" * 64,
                        payload_json={"ok": True},
                        expires_at=future,
                        created_at=now,
                    ),
                    AiDailyUsage(
                        usage_date=date(2025, 1, 1),
                        request_count=42,
                        input_tokens=1000,
                        output_tokens=250,
                        updated_at=past,
                    ),
                ]
            )
            db.commit()

            dry = cleanup_expired_usage_records(db, dry_run=True, now=now)
            assert (dry.dry_run, dry.rate_limit_eligible, dry.tailor_cache_eligible) == (True, 1, 1)
            assert (dry.rate_limit_deleted, dry.tailor_cache_deleted) == (0, 0)

            real = cleanup_expired_usage_records(db, dry_run=False, now=now)
            assert (real.rate_limit_deleted, real.tailor_cache_deleted) == (1, 1)

            assert [r.window_key for r in db.query(ApiRateLimitCounter).all()] == ["active_win"]
            assert [r.cache_key for r in db.query(AiTailorCache).all()] == ["d" * 64]

            # Daily AI accounting history remains completely intact.
            hist = db.get(AiDailyUsage, date(2025, 1, 1))
            assert hist is not None
            assert (hist.request_count, hist.input_tokens, hist.output_tokens) == (42, 1000, 250)

            # Second run is idempotent.
            second = cleanup_expired_usage_records(db, dry_run=False, now=now)
            assert (second.rate_limit_deleted, second.tailor_cache_deleted) == (0, 0)
    finally:
        engine.dispose()


def test_database_failure_prevents_false_success_and_cli_exits_cleanly(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Raise UsagePersistenceError on DB failures and verify CLI exits safely with non-zero code."""
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    now = utc_now()
    stale_pdf = upload_dir / "stale.pdf"
    _write_pdf_with_age(stale_pdf, age_days=40, now_ts=now.timestamp())

    # 1. Missing DB must fail closed before touching disk or usage tables.
    with pytest.raises(UsagePersistenceError):
        cleanup_stale_uploads(None, upload_dir, retention_days=30, dry_run=False, now=now)
    with pytest.raises(UsagePersistenceError):
        cleanup_expired_usage_records(None, dry_run=False, now=now)
    assert stale_pdf.exists()

    # 2. Database error during maintenance run raises cleanly instead of partial success.
    engine, factory = _make_migrated_sqlite_factory(tmp_path, "cli_test.db")
    try:
        with factory() as db:
            with patch.object(db, "execute", side_effect=OperationalError("stmt", {}, Exception("down"))):
                with pytest.raises(UsagePersistenceError):
                    cleanup_stale_uploads(db, upload_dir, retention_days=30, dry_run=False, now=now)
        assert stale_pdf.exists()

        # 3. End-to-end CLI invocation against temp DB (--dry-run then live).
        with patch("app.db.session.SessionLocal", factory):
            rc_dry = cleanup_cli_main(
                ["--dry-run", "--retention-days", "30", "--upload-dir", str(upload_dir)]
            )
            assert rc_dry == 0
            dry_payload = json.loads(capsys.readouterr().out)
            assert dry_payload["dry_run"] is True
            assert dry_payload["uploads"]["eligible"] == 1
            assert dry_payload["uploads"]["deleted"] == 0
            assert stale_pdf.exists()

            rc_live = cleanup_cli_main(
                ["--retention-days", "30", "--upload-dir", str(upload_dir)]
            )
            assert rc_live == 0
            live_payload = json.loads(capsys.readouterr().out)
            assert live_payload["dry_run"] is False
            assert live_payload["uploads"]["deleted"] == 1
            assert not stale_pdf.exists()

        # 4. CLI fails non-zero when SessionLocal is unconfigured or negative retention is passed.
        with patch("app.db.session.SessionLocal", None):
            assert cleanup_cli_main(["--upload-dir", str(upload_dir)]) == 1
            capsys.readouterr()

        with patch("app.db.session.SessionLocal", factory):
            assert cleanup_cli_main(["--retention-days", "-5", "--upload-dir", str(upload_dir)]) == 2
            capsys.readouterr()
    finally:
        engine.dispose()


def test_combined_maintenance_helper_safe_repeat(tmp_path: Path) -> None:
    """Verify run_maintenance_cleanup coordinates usage & upload pruning across repeated calls."""
    engine, factory = _make_migrated_sqlite_factory(tmp_path, "combined.db")
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir()
    now = utc_now()
    _write_pdf_with_age(upload_dir / "old_orphan.pdf", age_days=20, now_ts=now.timestamp())

    try:
        with factory() as db:
            first = run_maintenance_cleanup(
                db,
                upload_dir=upload_dir,
                retention_days=7,
                dry_run=False,
                now=now,
            )
            assert first.uploads.deleted == 1
            assert first.uploads.orphaned_deleted == 1

            second = run_maintenance_cleanup(
                db,
                upload_dir=upload_dir,
                retention_days=7,
                dry_run=False,
                now=now,
            )
            assert second.uploads.deleted == 0
            assert second.usage.rate_limit_deleted == 0
            assert second.usage.tailor_cache_deleted == 0
    finally:
        engine.dispose()
