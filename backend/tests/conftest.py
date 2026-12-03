"""Shared pytest configuration ensuring tests never touch local user storage databases."""

from unittest.mock import patch

import pytest


@pytest.fixture
def anyio_backend() -> str:
    """Run AnyIO async tests on asyncio only (Trio is not a project dependency)."""
    return "asyncio"


@pytest.fixture(autouse=True)
def _isolate_from_local_sqlite_db():
    """Keep tests isolated from the default local storage SQLite database file."""
    with patch("app.db.session.SessionLocal", None):
        yield
