from types import SimpleNamespace

from pydantic import ValidationError
import pytest

from app.ai import (
    AIConfigurationError,
    AIGenerationRequest,
    AIMissingCredentialsError,
    AIRateLimitError,
    AIServiceError,
    AITimeoutError,
    DisabledAIProvider,
    GeminiProvider,
    get_ai_provider,
    get_ai_provider_status,
)
from app.core.config import Settings


def test_ai_settings_defaults_and_compatibility() -> None:
    """Verify default AI config keeps deterministic mode active alongside SQLite/PostgreSQL."""
    cfg = Settings(_env_file=None)
    assert cfg.AI_PROVIDER == "none"
    assert cfg.GEMINI_API_KEY is None
    assert cfg.GEMINI_MODEL == "gemini-2.5-flash"
    assert cfg.AI_REQUEST_TIMEOUT == 15.0
    assert cfg.is_gemini_configured is False
    assert cfg.DATABASE_URL == "sqlite:///./storage/ai_resume_analyzer.db"

    pg_cfg = Settings(
        _env_file=None,
        DATABASE_URL="postgresql+psycopg://user:pass@localhost:5432/ai_resume_analyzer",
        AI_PROVIDER="  GEMINI ",
        GEMINI_API_KEY="   ",
    )
    assert pg_cfg.DATABASE_URL.startswith("postgresql+psycopg://")
    assert pg_cfg.AI_PROVIDER == "gemini"
    assert pg_cfg.GEMINI_API_KEY is None
    assert pg_cfg.is_gemini_configured is False


def test_ai_settings_reject_invalid_values() -> None:
    """Verify unsupported AI providers, blank model names, and bad timeouts fail fast."""
    with pytest.raises(ValidationError):
        Settings(_env_file=None, AI_PROVIDER="openai")

    with pytest.raises(ValidationError):
        Settings(_env_file=None, GEMINI_MODEL="   ")

    with pytest.raises(ValidationError):
        Settings(_env_file=None, AI_REQUEST_TIMEOUT=0)

    with pytest.raises(ValidationError):
        Settings(_env_file=None, AI_REQUEST_TIMEOUT=180.0)


def test_disabled_provider_factory_and_status() -> None:
    """Verify AI_PROVIDER='none' resolves to DisabledAIProvider cleanly."""
    cfg = Settings(_env_file=None, AI_PROVIDER="none")
    provider = get_ai_provider(cfg)
    assert isinstance(provider, DisabledAIProvider)
    assert provider.is_configured() is False

    status_info = get_ai_provider_status(cfg)
    assert status_info.provider == "none"
    assert status_info.configured is False
    assert status_info.model is None
    assert status_info.fallback_mode == "deterministic"

    req = AIGenerationRequest(prompt="Summarize backend experience.")
    with pytest.raises(AIConfigurationError) as exc_info:
        provider.generate_text(req)
    assert exc_info.value.status_code == 503


def test_gemini_provider_missing_key_raises_credentials_error() -> None:
    """Verify Gemini without GEMINI_API_KEY raises AIMissingCredentialsError."""
    cfg = Settings(_env_file=None, AI_PROVIDER="gemini", GEMINI_API_KEY=None)
    provider = get_ai_provider(cfg)
    assert isinstance(provider, GeminiProvider)
    assert provider.is_configured() is False

    status_info = get_ai_provider_status(cfg)
    assert status_info.provider == "gemini"
    assert status_info.configured is False
    assert status_info.model == "gemini-2.5-flash"

    req = AIGenerationRequest(prompt="Improve bullet clarity.")
    with pytest.raises(AIMissingCredentialsError) as exc_info:
        provider.generate_text(req)
    assert exc_info.value.status_code == 503
    assert exc_info.value.provider == "gemini"


def test_gemini_provider_masks_secrets_in_config_and_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify configured API keys never leak into repr, status, or error messages."""
    dummy_secret = "AIzaDummySecretKeyShouldNeverLeak98765"
    cfg = Settings(
        _env_file=None,
        AI_PROVIDER="gemini",
        GEMINI_API_KEY=dummy_secret,
        GEMINI_MODEL="gemini-2.5-flash",
        AI_REQUEST_TIMEOUT=12.5,
    )
    assert cfg.is_gemini_configured is True
    assert dummy_secret not in repr(cfg)
    assert dummy_secret not in str(cfg)
    assert dummy_secret not in str(cfg.model_dump())

    provider = get_ai_provider(cfg)
    assert isinstance(provider, GeminiProvider)
    assert provider.is_configured() is True
    assert dummy_secret not in repr(provider)

    status_info = get_ai_provider_status(cfg)
    assert status_info.configured is True
    assert status_info.timeout_seconds == 12.5
    assert dummy_secret not in status_info.model_dump_json()

    class _FailingClient:
        def __init__(self, **_kwargs) -> None:
            self.models = self

        def generate_content(self, **_kwargs):
            raise RuntimeError(f"upstream failed with {dummy_secret}")

    monkeypatch.setattr("app.ai.gemini_provider.genai.Client", _FailingClient)
    req = AIGenerationRequest(prompt="Rewrite summary without inventing skills.")
    with pytest.raises(AIServiceError) as exc_info:
        provider.generate_text(req)
    assert exc_info.value.status_code == 502
    assert dummy_secret not in str(exc_info.value)


def test_provider_error_hierarchy_and_factory_guard() -> None:
    """Verify timeout, rate-limit, and unsupported-provider errors carry safe metadata."""
    timeout_err = AITimeoutError(provider="gemini")
    assert timeout_err.status_code == 504
    assert timeout_err.provider == "gemini"

    rate_err = AIRateLimitError(provider="gemini", retry_after_seconds=30)
    assert rate_err.status_code == 429
    assert rate_err.retry_after_seconds == 30

    bad_cfg = SimpleNamespace(
        AI_PROVIDER="unsupported",
        GEMINI_API_KEY=None,
        GEMINI_MODEL="gemini-2.5-flash",
        AI_REQUEST_TIMEOUT=15.0,
    )
    with pytest.raises(AIConfigurationError) as exc_info:
        get_ai_provider(bad_cfg)  # type: ignore[arg-type]
    assert exc_info.value.status_code == 503
