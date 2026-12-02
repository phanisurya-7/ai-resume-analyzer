from app.core.config import BACKEND_DIR, settings
from app.resume import pdf_extractor, schemas, validators


def test_settings_defaults_load() -> None:
    """Verify application and upload configuration defaults load cleanly."""
    assert settings.APP_NAME == "AI Resume Analyzer"
    assert settings.APP_VERSION == "1.0.0"
    assert settings.API_V1_PREFIX == "/api/v1"
    assert settings.MAX_UPLOAD_SIZE == 5 * 1024 * 1024
    assert settings.ALLOWED_FILE_EXTENSIONS == [".pdf"]
    assert settings.FRONTEND_URL in settings.cors_origins_list
    assert settings.upload_path == BACKEND_DIR / "storage" / "uploads"


def test_resume_module_placeholders_import() -> None:
    """Verify resume module placeholder interfaces and schemas import cleanly."""
    assert hasattr(pdf_extractor, "extract_text_from_pdf")
    assert hasattr(validators, "validate_resume_upload")
    assert hasattr(schemas, "ResumeValidationResult")
    assert hasattr(schemas, "ResumeExtractionResult")
