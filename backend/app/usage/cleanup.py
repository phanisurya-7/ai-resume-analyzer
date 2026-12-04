"""Safe maintenance cleanup utilities for stale PDFs and expired usage records."""

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
import logging
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.base import utc_now
from app.models.resume import ResumeDocument, ResumeVersion
from app.models.usage import AiTailorCache, ApiRateLimitCounter
from app.usage.repository import (
    UsagePersistenceError,
    prune_expired_rate_limit_counters,
    prune_expired_tailor_cache,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class StaleUploadCleanupSummary:
    """Audit and execution summary for stale PDF retention cleanup."""

    retention_days: int
    dry_run: bool
    examined: int = 0
    eligible: int = 0
    deleted: int = 0
    skipped: int = 0
    failed: int = 0
    orphaned_examined: int = 0
    orphaned_eligible: int = 0
    orphaned_deleted: int = 0
    preserved_with_versions: int = 0
    preserved_recent: int = 0
    missing_from_disk: int = 0
    unsafe_rejected: int = 0


@dataclass(frozen=True)
class ExpiredUsageCleanupSummary:
    """Summary of expired rate-limit counter and tailoring cache cleanup."""

    dry_run: bool
    rate_limit_eligible: int = 0
    tailor_cache_eligible: int = 0
    rate_limit_deleted: int = 0
    tailor_cache_deleted: int = 0


@dataclass(frozen=True)
class MaintenanceCleanupSummary:
    """Combined summary returned by manual/scheduled maintenance runs."""

    dry_run: bool
    retention_days: int
    uploads: StaleUploadCleanupSummary
    usage: ExpiredUsageCleanupSummary

    def to_dict(self) -> dict[str, object]:
        """Serialize summary to plain JSON-friendly primitives."""
        return asdict(self)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _is_safe_pdf_filename(filename: str) -> bool:
    if not filename or filename in {".", ".."}:
        return False
    if "/" in filename or "\\" in filename or "\x00" in filename:
        return False
    return Path(filename).name == filename and filename.lower().endswith(".pdf")


def _validate_upload_entry(entry: Path, resolved_root: Path) -> bool:
    """Reject symlinks and any path resolving outside the configured upload directory."""
    if entry.is_symlink():
        return False
    if entry.name in {".", ".."} or not _is_safe_pdf_filename(entry.name):
        return False
    try:
        resolved = entry.resolve(strict=False)
    except OSError:
        return False
    return resolved.parent == resolved_root


def cleanup_stale_uploads(
    db: Session | None,
    upload_dir: Path,
    retention_days: int,
    *,
    dry_run: bool = False,
    now: datetime | None = None,
) -> StaleUploadCleanupSummary:
    """Safely prune stale abandoned PDFs while preserving all saved-version sources and DB rows."""
    if isinstance(retention_days, bool) or retention_days < 0:
        raise ValueError("retention_days must be a non-negative integer.")

    if retention_days == 0:
        return StaleUploadCleanupSummary(retention_days=0, dry_run=dry_run)

    if db is None:
        raise UsagePersistenceError(
            "Database session is required to verify saved resume versions before PDF cleanup."
        )

    try:
        rows = db.execute(
            select(
                ResumeDocument.stored_filename,
                func.count(ResumeVersion.id),
            )
            .outerjoin(
                ResumeVersion,
                ResumeVersion.resume_document_id == ResumeDocument.id,
            )
            .group_by(ResumeDocument.id, ResumeDocument.stored_filename)
        ).all()
        if db.in_transaction() and not (db.new or db.dirty or db.deleted):
            db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.warning("Database error while verifying saved versions during upload cleanup.")
        raise UsagePersistenceError() from None

    version_counts: dict[str, int] = {}
    for stored_filename, version_count in rows:
        if isinstance(stored_filename, str) and _is_safe_pdf_filename(stored_filename):
            version_counts[stored_filename] = max(
                version_counts.get(stored_filename, 0),
                int(version_count or 0),
            )

    if upload_dir.is_symlink():
        logger.warning("Refusing stale upload cleanup on symlink upload directory.")
        return StaleUploadCleanupSummary(
            retention_days=retention_days,
            dry_run=dry_run,
            failed=1,
            unsafe_rejected=1,
        )

    if not upload_dir.exists() or not upload_dir.is_dir():
        missing_count = len(version_counts)
        return StaleUploadCleanupSummary(
            retention_days=retention_days,
            dry_run=dry_run,
            missing_from_disk=missing_count,
        )

    resolved_root = upload_dir.resolve()
    current_time = _as_utc(now) if now is not None else utc_now()
    cutoff = current_time - timedelta(days=retention_days)

    examined = 0
    eligible = 0
    deleted = 0
    skipped = 0
    failed = 0
    orphaned_examined = 0
    orphaned_eligible = 0
    orphaned_deleted = 0
    preserved_with_versions = 0
    preserved_recent = 0
    missing_from_disk = 0
    unsafe_rejected = 0

    try:
        entries = sorted(upload_dir.iterdir(), key=lambda p: p.name)
    except OSError:
        logger.warning("Failed to list configured upload directory during cleanup.")
        return StaleUploadCleanupSummary(
            retention_days=retention_days,
            dry_run=dry_run,
            failed=1,
        )

    seen_filenames: set[str] = set()
    for entry in entries:
        # Reject symlinked .pdf entries before following links; ignore non-PDF entries safely.
        if entry.is_symlink():
            if entry.name.lower().endswith(".pdf"):
                examined += 1
                failed += 1
                unsafe_rejected += 1
                logger.warning("Rejected symlink entry inside upload directory during cleanup.")
            continue

        if entry.suffix.lower() != ".pdf":
            continue

        if not _validate_upload_entry(entry, resolved_root):
            examined += 1
            failed += 1
            unsafe_rejected += 1
            logger.warning("Rejected unsafe path entry inside upload directory during cleanup.")
            continue

        try:
            is_regular_file = entry.is_file()
        except OSError:
            examined += 1
            failed += 1
            continue

        if not is_regular_file:
            continue

        examined += 1
        seen_filenames.add(entry.name)
        is_orphan = entry.name not in version_counts
        saved_versions = version_counts.get(entry.name, 0)
        if is_orphan:
            orphaned_examined += 1

        try:
            stat_res = entry.lstat()
        except FileNotFoundError:
            missing_from_disk += 1
            continue
        except OSError:
            failed += 1
            continue

        file_mtime = datetime.fromtimestamp(stat_res.st_mtime, tz=timezone.utc)
        if saved_versions > 0:
            skipped += 1
            preserved_with_versions += 1
            continue

        if file_mtime >= cutoff:
            skipped += 1
            preserved_recent += 1
            continue

        eligible += 1
        if is_orphan:
            orphaned_eligible += 1

        if dry_run:
            continue

        try:
            entry.unlink()
        except FileNotFoundError:
            missing_from_disk += 1
        except OSError:
            failed += 1
            logger.warning("Filesystem error while removing stale PDF upload.")
        else:
            deleted += 1
            if is_orphan:
                orphaned_deleted += 1

    for known_name in version_counts:
        if known_name not in seen_filenames:
            missing_from_disk += 1

    return StaleUploadCleanupSummary(
        retention_days=retention_days,
        dry_run=dry_run,
        examined=examined,
        eligible=eligible,
        deleted=deleted,
        skipped=skipped,
        failed=failed,
        orphaned_examined=orphaned_examined,
        orphaned_eligible=orphaned_eligible,
        orphaned_deleted=orphaned_deleted,
        preserved_with_versions=preserved_with_versions,
        preserved_recent=preserved_recent,
        missing_from_disk=missing_from_disk,
        unsafe_rejected=unsafe_rejected,
    )


def cleanup_expired_usage_records(
    db: Session | None,
    *,
    dry_run: bool = False,
    now: datetime | None = None,
) -> ExpiredUsageCleanupSummary:
    """Prune expired rate-limit counters and tailoring cache rows without deleting daily AI history."""
    if db is None:
        raise UsagePersistenceError()

    cutoff = _as_utc(now) if now is not None else utc_now()

    if dry_run:
        try:
            rl_eligible = int(
                db.scalar(
                    select(func.count())
                    .select_from(ApiRateLimitCounter)
                    .where(ApiRateLimitCounter.expires_at <= cutoff)
                )
                or 0
            )
            cache_eligible = int(
                db.scalar(
                    select(func.count())
                    .select_from(AiTailorCache)
                    .where(AiTailorCache.expires_at <= cutoff)
                )
                or 0
            )
            if db.in_transaction() and not (db.new or db.dirty or db.deleted):
                db.commit()
        except SQLAlchemyError:
            db.rollback()
            logger.warning("Database error while counting expired usage records.")
            raise UsagePersistenceError() from None

        return ExpiredUsageCleanupSummary(
            dry_run=True,
            rate_limit_eligible=rl_eligible,
            tailor_cache_eligible=cache_eligible,
        )

    rate_limit_deleted = prune_expired_rate_limit_counters(db, now=cutoff)
    tailor_cache_deleted = prune_expired_tailor_cache(db, now=cutoff)
    return ExpiredUsageCleanupSummary(
        dry_run=False,
        rate_limit_eligible=rate_limit_deleted,
        tailor_cache_eligible=tailor_cache_deleted,
        rate_limit_deleted=rate_limit_deleted,
        tailor_cache_deleted=tailor_cache_deleted,
    )


def run_maintenance_cleanup(
    db: Session | None,
    *,
    upload_dir: Path,
    retention_days: int,
    dry_run: bool = False,
    now: datetime | None = None,
) -> MaintenanceCleanupSummary:
    """Execute expired usage pruning and stale upload retention cleanup cleanly."""
    usage_summary = cleanup_expired_usage_records(db, dry_run=dry_run, now=now)
    upload_summary = cleanup_stale_uploads(
        db,
        upload_dir=upload_dir,
        retention_days=retention_days,
        dry_run=dry_run,
        now=now,
    )
    return MaintenanceCleanupSummary(
        dry_run=dry_run,
        retention_days=retention_days,
        uploads=upload_summary,
        usage=usage_summary,
    )
