"""Database engine and session lifecycle helpers."""

from collections.abc import Generator
import logging

from fastapi import HTTPException, status
from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.exc import ArgumentError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.db.url import normalize_database_url

logger = logging.getLogger(__name__)


def build_engine(database_url: str) -> Engine:
    """Create a configured SQLAlchemy engine for PostgreSQL or SQLite."""
    normalized_url = normalize_database_url(database_url, create_sqlite_dir=True)
    connect_args: dict = {}

    if normalized_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False

    try:
        eng = create_engine(
            normalized_url,
            pool_pre_ping=True,
            connect_args=connect_args,
        )
    except ArgumentError:
        raise ValueError("Invalid database URL configuration.") from None

    if normalized_url.startswith("sqlite"):
        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=5000")
            cursor.close()

    return eng


database_config_error: bool = False
engine: Engine | None = None
if settings.DATABASE_URL and settings.DATABASE_URL.strip():
    try:
        engine = build_engine(settings.DATABASE_URL)
    except ValueError:
        database_config_error = True
        logger.warning("Database initialization skipped due to invalid DATABASE_URL configuration.")

SessionLocal: sessionmaker[Session] | None = (
    sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=engine,
    )
    if engine is not None
    else None
)


def ping_database_readiness() -> str:
    """Execute a lightweight SELECT 1 check and always close connection resources."""
    if database_config_error:
        return "invalid_configuration"

    raw_url = settings.DATABASE_URL
    if not raw_url or not raw_url.strip():
        return "not_configured"

    try:
        normalize_database_url(raw_url, create_sqlite_dir=False)
    except ValueError:
        return "invalid_configuration"

    if SessionLocal is None:
        return "not_configured"

    db = SessionLocal()
    try:
        db.execute(text("SELECT 1")).scalar()
        return "ready"
    except (SQLAlchemyError, OSError) as exc:
        logger.warning("Database readiness check failed (%s).", type(exc).__name__)
        return "unavailable"
    except Exception as exc:
        logger.warning("Unexpected database readiness failure (%s).", type(exc).__name__)
        return "unavailable"
    finally:
        close_fn = getattr(db, "close", None)
        if callable(close_fn):
            try:
                close_fn()
            except Exception:
                pass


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
