import pytest
from pydantic import ValidationError

from app.core.config import BACKEND_DIR, Settings, settings
from app.resume import pdf_extractor, schemas, validators


def test_settings_defaults_load() -> None:
    """Verify application, security, and local SQLite configuration defaults load cleanly."""
    clean_settings = Settings(_env_file=None)
    assert clean_settings.APP_NAME == "AI Resume Analyzer"
    assert clean_settings.APP_VERSION == "1.0.0"
    assert clean_settings.API_V1_PREFIX == "/api/v1"
    assert clean_settings.DEBUG is False
    assert clean_settings.DATABASE_URL == "sqlite:///./storage/ai_resume_analyzer.db"
    assert settings.MAX_UPLOAD_SIZE == 5 * 1024 * 1024
    assert settings.ALLOWED_FILE_EXTENSIONS == [".pdf"]
    assert settings.FRONTEND_URL in settings.cors_origins_list
    assert settings.upload_path == BACKEND_DIR / "storage" / "uploads"

    # PostgreSQL and DEBUG overrides via keyword/environment remain fully supported.
    pg_settings = Settings(
        _env_file=None,
        DEBUG=True,
        DATABASE_URL="postgresql+psycopg://user:pass@localhost:5432/ai_resume_analyzer",
    )
    assert pg_settings.DEBUG is True
    assert pg_settings.DATABASE_URL.startswith("postgresql+psycopg://")


def test_resume_module_exports_import() -> None:
    """Verify core resume module interfaces and schemas import cleanly."""
    assert hasattr(pdf_extractor, "extract_text_from_pdf")
    assert hasattr(validators, "validate_and_store_resume")
    assert hasattr(schemas, "ResumeValidationResult")
    assert hasattr(schemas, "ResumeExtractionResult")


def test_parse_cors_origins_json_comma_list_and_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify CORS_ORIGINS accepts JSON arrays, comma-separated strings, and Python lists."""
    json_settings = Settings(
        _env_file=None,
        CORS_ORIGINS='["https://example.vercel.app","https://another.vercel.app"]',
        FRONTEND_URL="https://example.vercel.app",
    )
    assert json_settings.CORS_ORIGINS == [
        "https://example.vercel.app",
        "https://another.vercel.app",
    ]
    assert json_settings.cors_origins_list == [
        "https://example.vercel.app",
        "https://another.vercel.app",
    ]

    whitespace_json_settings = Settings(
        _env_file=None,
        CORS_ORIGINS='[ " https://example.vercel.app " , "" , "   " , "https://another.vercel.app" ]',
    )
    assert whitespace_json_settings.CORS_ORIGINS == [
        "https://example.vercel.app",
        "https://another.vercel.app",
    ]

    empty_json_settings = Settings(_env_file=None, CORS_ORIGINS="[]")
    assert empty_json_settings.CORS_ORIGINS == []

    comma_settings = Settings(
        _env_file=None,
        CORS_ORIGINS=" https://example.vercel.app , , https://another.vercel.app , ",
    )
    assert comma_settings.CORS_ORIGINS == [
        "https://example.vercel.app",
        "https://another.vercel.app",
    ]

    empty_str_settings = Settings(_env_file=None, CORS_ORIGINS="   ")
    assert empty_str_settings.CORS_ORIGINS == []

    list_settings = Settings(
        _env_file=None,
        CORS_ORIGINS=[" https://example.vercel.app ", "", "https://another.vercel.app"],
    )
    assert list_settings.CORS_ORIGINS == [
        "https://example.vercel.app",
        "https://another.vercel.app",
    ]

    # Simulate Render-style environment variable injection
    monkeypatch.setenv(
        "CORS_ORIGINS",
        '["https://render-preview.vercel.app","https://prod.vercel.app"]',
    )
    env_settings = Settings(_env_file=None)
    assert env_settings.CORS_ORIGINS == [
        "https://render-preview.vercel.app",
        "https://prod.vercel.app",
    ]


@pytest.mark.parametrize(
    "invalid_origins",
    [
        '["https://example.vercel.app"',
        '{"origin": "https://example.vercel.app"}',
        '["https://example.vercel.app", 123]',
        "[null]",
        ["https://example.vercel.app", 456],
        123,
        None,
        "*",
        '["*"]',
    ],
)
def test_parse_cors_origins_rejects_invalid_and_wildcard_inputs(
    invalid_origins: object,
) -> None:
    """Verify malformed JSON, non-string entries, invalid types, and wildcards fail cleanly."""
    with pytest.raises(ValidationError):
        Settings(_env_file=None, CORS_ORIGINS=invalid_origins)  # type: ignore[arg-type]
