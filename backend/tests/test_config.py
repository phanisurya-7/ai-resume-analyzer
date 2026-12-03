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


def test_resume_module_placeholders_import() -> None:
    """Verify resume module placeholder interfaces and schemas import cleanly."""
    assert hasattr(pdf_extractor, "extract_text_from_pdf")
    assert hasattr(validators, "validate_resume_upload")
    assert hasattr(schemas, "ResumeValidationResult")
    assert hasattr(schemas, "ResumeExtractionResult")
