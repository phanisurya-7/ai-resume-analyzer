"""Manual / cron-friendly CLI entrypoint for ResumeAI maintenance cleanup."""

import argparse
import json
from pathlib import Path
import sys

from app.core.config import settings
import app.db.session as db_session
from app.usage.cleanup import run_maintenance_cleanup
from app.usage.repository import UsagePersistenceError


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Prune expired rate-limit/cache rows and stale abandoned PDFs "
            "(preserving saved resume versions and daily AI usage history)."
        )
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Inspect and report eligible items without deleting files or rows.",
    )
    parser.add_argument(
        "--retention-days",
        type=int,
        default=None,
        help="Override PDF_RETENTION_DAYS (0 disables PDF deletion).",
    )
    parser.add_argument(
        "--upload-dir",
        type=Path,
        default=None,
        help="Override configured UPLOAD_DIR path.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run maintenance cleanup once and exit non-zero on validation or DB failures."""
    args = _parse_args(argv)
    effective_retention = (
        args.retention_days if args.retention_days is not None else settings.PDF_RETENTION_DAYS
    )
    if effective_retention < 0:
        print(
            json.dumps({"error": "retention-days must be a non-negative integer."}),
            file=sys.stderr,
        )
        return 2

    if db_session.SessionLocal is None:
        print(
            json.dumps({"error": "Database session is not configured. Check DATABASE_URL."}),
            file=sys.stderr,
        )
        return 1

    upload_dir = args.upload_dir if args.upload_dir is not None else settings.upload_path
    try:
        with db_session.SessionLocal() as db:
            summary = run_maintenance_cleanup(
                db,
                upload_dir=upload_dir,
                retention_days=effective_retention,
                dry_run=bool(args.dry_run),
            )
    except UsagePersistenceError as exc:
        print(json.dumps({"error": exc.detail}), file=sys.stderr)
        return 1
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2

    print(json.dumps(summary.to_dict(), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
