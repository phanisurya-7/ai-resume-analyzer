"""Shared database URL normalization utilities for SQLAlchemy and Alembic."""

from pathlib import Path

from app.core.config import BACKEND_DIR


def normalize_database_url(
    database_url: str,
    *,
    create_sqlite_dir: bool = False,
) -> str:
    """Normalize PostgreSQL URLs to psycopg v3 and resolve relative SQLite paths."""
    cleaned = database_url.strip()
    if not cleaned:
        raise ValueError("Database URL must not be empty.")

    scheme, sep, rest = cleaned.partition("://")
    if not sep:
        raise ValueError("Database URL must include a valid scheme.")

    lower_scheme = scheme.lower()
    if lower_scheme in {"postgres", "postgresql"}:
        return f"postgresql+psycopg://{rest}"

    if lower_scheme == "sqlite" and cleaned.lower().startswith("sqlite:///"):
        raw_path = cleaned[len("sqlite:///") :]
        if raw_path and not raw_path.startswith(":memory:"):
            db_path = Path(raw_path)
            if not db_path.is_absolute():
                db_path = BACKEND_DIR / db_path
                cleaned = f"sqlite:///{db_path.as_posix()}"
            if create_sqlite_dir:
                db_path.parent.mkdir(parents=True, exist_ok=True)
        return cleaned

    return cleaned
