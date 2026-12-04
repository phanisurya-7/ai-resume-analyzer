"""Shared pytest configuration ensuring tests never touch local user storage databases."""

from unittest.mock import patch

import pytest
from sqlalchemy.orm import sessionmaker

from app.core.config import settings
from app.db.base import Base
import app.db.session as db_session
from app.models import resume, usage


@pytest.fixture
def anyio_backend() -> str:
    """Run AnyIO async tests on asyncio only (Trio is not a project dependency)."""
    return "asyncio"


@pytest.fixture(autouse=True)
def _isolate_from_local_sqlite_db():
    """Keep tests isolated from local SQLite storage unless a test explicitly mounts a DB."""
    with (
        patch("app.db.session.SessionLocal", None),
        patch.object(settings, "RATE_LIMIT_ENABLED", False),
    ):
        yield


@pytest.fixture
def isolated_usage_db(tmp_path_factory: pytest.TempPathFactory):
    """Opt-in temporary SQLite database for unit tests exercising mocked Gemini flows."""
    _ = (resume, usage)
    db_dir = tmp_path_factory.mktemp("usage_db")
    db_path = db_dir / "isolated_usage.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    engine = db_session.build_engine(db_url)
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    with patch("app.db.session.SessionLocal", factory):
        yield factory
    engine.dispose()
