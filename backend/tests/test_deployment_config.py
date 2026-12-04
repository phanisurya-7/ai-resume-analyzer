"""Tests for Phase 8.2.1: Vercel SPA rewrite, PostgreSQL URL normalization, and .env loading."""

from contextlib import nullcontext
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
import pytest

from app.core.config import BACKEND_DIR, Settings
import app.db.session as db_session
from app.db.url import normalize_database_url


# ---------------------------------------------------------------------------
# 1. PostgreSQL & SQLite URL normalization tests
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "raw_url,expected_url",
    [
        (
            "postgres://user:secret%21pass@db.example.com:5432/resume_db",
            "postgresql+psycopg://user:secret%21pass@db.example.com:5432/resume_db",
        ),
        (
            "postgresql://user:secret@db.example.com:5432/resume_db",
            "postgresql+psycopg://user:secret@db.example.com:5432/resume_db",
        ),
        (
            "POSTGRES://user:pass@host:5432/db?sslmode=require&connect_timeout=10",
            "postgresql+psycopg://user:pass@host:5432/db?sslmode=require&connect_timeout=10",
        ),
        (
            "PostgreSQL://user:pass@host:6543/postgres?sslmode=require",
            "postgresql+psycopg://user:pass@host:6543/postgres?sslmode=require",
        ),
        (
            "postgresql+psycopg://user:pass@host:5432/resume_db?sslmode=require",
            "postgresql+psycopg://user:pass@host:5432/resume_db?sslmode=require",
        ),
        (
            "postgresql+asyncpg://user:pass@host:5432/resume_db",
            "postgresql+asyncpg://user:pass@host:5432/resume_db",
        ),
        (
            "postgresql+psycopg2://user:pass@host:5432/resume_db",
            "postgresql+psycopg2://user:pass@host:5432/resume_db",
        ),
        (
            "mysql+pymysql://user:pass@host:3306/app",
            "mysql+pymysql://user:pass@host:3306/app",
        ),
        (
            "sqlite:///:memory:",
            "sqlite:///:memory:",
        ),
    ],
)
def test_normalize_database_url_preserves_and_converts_schemes(
    raw_url: str,
    expected_url: str,
) -> None:
    """Normalize postgres/postgresql URLs to psycopg v3 while keeping options & other drivers intact."""
    assert normalize_database_url(raw_url) == expected_url


def test_normalize_database_url_resolves_relative_sqlite_against_backend_dir() -> None:
    """Resolve relative SQLite file paths consistently against BACKEND_DIR."""
    expected_path = (BACKEND_DIR / "storage" / "custom.db").as_posix()
    assert normalize_database_url("sqlite:///./storage/custom.db") == f"sqlite:///{expected_path}"


def test_normalize_and_build_engine_do_not_expose_credentials_on_error() -> None:
    """Reject malformed URLs cleanly without leaking sensitive credentials in exception strings."""
    secret_pw = "SuperSecretPassword987!"
    with pytest.raises(ValueError) as empty_exc:
        normalize_database_url("   ")
    assert secret_pw not in str(empty_exc.value)

    with patch("app.db.session.create_engine") as mock_create_engine:
        mock_create_engine.return_value = SimpleNamespace(dialect=SimpleNamespace(name="postgresql"))
        db_session.build_engine(f"postgres://appuser:{secret_pw}@db.host:5432/appdb?sslmode=require")
        called_url = mock_create_engine.call_args.args[0]
        assert called_url == (
            f"postgresql+psycopg://appuser:{secret_pw}@db.host:5432/appdb?sslmode=require"
        )
        assert mock_create_engine.call_args.kwargs["pool_pre_ping"] is True
        assert mock_create_engine.call_args.kwargs["connect_args"] == {}

    from sqlalchemy.exc import ArgumentError

    with patch("app.db.session.create_engine", side_effect=ArgumentError(f"bad url {secret_pw}")):
        with pytest.raises(ValueError) as err_info:
            db_session.build_engine(f"postgres://appuser:{secret_pw}@bad:5432/appdb")
        assert secret_pw not in str(err_info.value)


def test_alembic_env_uses_shared_database_url_normalization() -> None:
    """Verify alembic/env.py resolves and normalizes postgres:// URLs via shared helper."""
    alembic_env_path = BACKEND_DIR / "alembic" / "env.py"

    class _FakeContext:
        config = SimpleNamespace(
            config_file_name=None,
            get_main_option=lambda _name: "postgres://u:p@pg.internal:5432/prod?sslmode=require",
        )

        @staticmethod
        def is_offline_mode() -> bool:
            return True

        @staticmethod
        def configure(**_kwargs) -> None:
            return None

        @staticmethod
        def begin_transaction():
            return nullcontext()

        @staticmethod
        def run_migrations() -> None:
            return None

    fake_alembic = SimpleNamespace(context=_FakeContext())
    spec = importlib.util.spec_from_file_location("test_alembic_env_module", alembic_env_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    with patch.dict("sys.modules", {"alembic": fake_alembic}):
        spec.loader.exec_module(module)
        resolved = module._resolve_database_url()

    assert resolved == "postgresql+psycopg://u:p@pg.internal:5432/prod?sslmode=require"


# ---------------------------------------------------------------------------
# 2. Reliable .env resolution & OS env precedence tests
# ---------------------------------------------------------------------------


def test_settings_env_file_path_is_pinned_to_backend_dir() -> None:
    """Ensure Settings resolves .env relative to BACKEND_DIR rather than current working dir."""
    configured_env_file = Settings.model_config.get("env_file")
    assert configured_env_file is not None
    assert Path(configured_env_file).resolve() == (BACKEND_DIR / ".env").resolve()


def test_env_loading_independent_of_cwd_and_os_env_precedence(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify .env anchored to a directory loads from any CWD while OS env vars still override."""
    fake_backend = tmp_path / "backend_dir"
    fake_backend.mkdir()
    other_cwd = tmp_path / "repo_root"
    other_cwd.mkdir()

    env_path = fake_backend / ".env"
    env_path.write_text(
        'GEMINI_MODEL="gemini-2.5-pro"\n'
        'RATE_LIMIT_HASH_SALT="dotenv-salt-at-least-16-chars"\n',
        encoding="utf-8",
    )

    class _AnchoredSettings(BaseSettings):
        model_config = SettingsConfigDict(
            env_file=fake_backend / ".env",
            env_file_encoding="utf-8",
            case_sensitive=True,
            extra="ignore",
        )
        APP_NAME: str = "AI Resume Analyzer"
        GEMINI_MODEL: str = "gemini-2.5-flash"
        RATE_LIMIT_HASH_SALT: SecretStr | None = None

    monkeypatch.chdir(other_cwd)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.delenv("RATE_LIMIT_HASH_SALT", raising=False)

    loaded = _AnchoredSettings()
    assert loaded.APP_NAME == "AI Resume Analyzer"
    assert loaded.GEMINI_MODEL == "gemini-2.5-pro"
    assert loaded.RATE_LIMIT_HASH_SALT is not None
    assert "dotenv-salt-at-least-16-chars" not in repr(loaded)

    # OS environment variables must take precedence over values in .env.
    monkeypatch.setenv("GEMINI_MODEL", "gemini-2.5-flash-lite")
    overridden = _AnchoredSettings()
    assert overridden.GEMINI_MODEL == "gemini-2.5-flash-lite"


# ---------------------------------------------------------------------------
# 3. Vercel SPA rewrite configuration tests
# ---------------------------------------------------------------------------


def test_frontend_vercel_json_spa_rewrite_config() -> None:
    """Verify frontend/vercel.json is valid JSON with SPA rewrite targeting /index.html."""
    vercel_path = BACKEND_DIR.parent / "frontend" / "vercel.json"
    assert vercel_path.is_file()

    payload = json.loads(vercel_path.read_text(encoding="utf-8"))
    assert isinstance(payload, dict)
    rewrites = payload.get("rewrites")
    assert isinstance(rewrites, list) and len(rewrites) >= 1
    assert any(
        isinstance(rule, dict)
        and rule.get("source") == "/(.*)"
        and rule.get("destination") == "/index.html"
        for rule in rewrites
    )
