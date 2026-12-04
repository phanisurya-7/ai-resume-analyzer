"""Database engine and session lifecycle helpers."""

from collections.abc import Generator
from pathlib import Path

from fastapi import HTTPException, status
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import BACKEND_DIR, settings


def build_engine(database_url: str) -> Engine:
    """Create a configured SQLAlchemy engine for PostgreSQL or SQLite."""
    normalized_url = database_url.strip()
    connect_args: dict = {}

    if normalized_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
        # Ensure parent directory exists for relative/file SQLite URLs.
        if normalized_url.startswith("sqlite:///") and not normalized_url.startswith(
            "sqlite:///:memory:"
        ):
            raw_path = normalized_url.removeprefix("sqlite:///")
            db_path = Path(raw_path)
            if not db_path.is_absolute():
                db_path = BACKEND_DIR / db_path
                normalized_url = f"sqlite:///{db_path.as_posix()}"
            db_path.parent.mkdir(parents=True, exist_ok=True)

    eng = create_engine(
        normalized_url,
        pool_pre_ping=True,
        connect_args=connect_args,
    )

    if normalized_url.startswith("sqlite"):
        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.close()

    return eng


engine: Engine | None = (
    build_engine(settings.DATABASE_URL) if settings.DATABASE_URL else None
)

SessionLocal: sessionmaker[Session] | None = (
    sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine,
    )
    if engine is not None
    else None
)


def get_db() -> Generator[Session, None, None]:
    """Yield a required database session or return HTTP 503 when unconfigured."""
    if SessionLocal is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Database persistence is not configured. Set DATABASE_URL and run "
                "Alembic migrations before using persistent version endpoints."
            ),
        )
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_optional_db() -> Generator[Session | None, None, None]:
    """Yield a database session if DATABASE_URL is configured, else None."""
    if SessionLocal is None:
        yield None
        return
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
