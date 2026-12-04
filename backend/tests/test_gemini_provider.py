import logging
from types import SimpleNamespace

from google.genai import errors as genai_errors
import httpx
from pydantic import SecretStr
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
)
from app.core.config import Settings


def test_gemini_generate_text_success_and_token_metadata(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify successful SDK invocation forwards config/timeout and normalizes token metadata."""
    captured: dict[str, object] = {}

    class _FakeModels:
        def generate_content(self, *, model: str, contents: str, config: object):
            captured["generate_model"] = model
            captured["generate_contents"] = contents
            captured["generate_config"] = config
            return SimpleNamespace(
                text="  Concise backend engineer summary.  ",
                usage_metadata=SimpleNamespace(
                    prompt_token_count=42,
                    candidates_token_count=18,
                ),
            )

    class _FakeClient:
        def __init__(self, *, api_key: str, http_options: object) -> None:
            captured["api_key"] = api_key
            captured["client_http_options"] = http_options
            captured["closed"] = False
            self.models = _FakeModels()

        def close(self) -> None:
            captured["closed"] = True

    monkeypatch.setattr("app.ai.gemini_provider.genai.Client", _FakeClient)

    cfg = Settings(
        _env_file=None,
        AI_PROVIDER="gemini",
        GEMINI_API_KEY="AIzaTestKey12345",
        GEMINI_MODEL="gemini-2.5-flash",
        AI_REQUEST_TIMEOUT=12.5,
    )
    provider = get_ai_provider(cfg)
    assert isinstance(provider, GeminiProvider)

    result = provider.generate_text(
        AIGenerationRequest(
            prompt="Rewrite the candidate summary cleanly.",
            system_instruction="Preserve all stated facts only.",
            temperature=0.1,
            max_output_tokens=256,
            response_mime_type="text/plain",
        )
    )

    assert captured["api_key"] == "AIzaTestKey12345"
    assert captured["client_http_options"].timeout == 12500
    assert captured["generate_model"] == "gemini-2.5-flash"
    assert captured["generate_contents"] == "Rewrite the candidate summary cleanly."
    assert captured["generate_config"].system_instruction == "Preserve all stated facts only."
    assert captured["generate_config"].temperature == 0.1
    assert captured["generate_config"].max_output_tokens == 256
    assert captured["generate_config"].response_mime_type == "text/plain"
    assert captured["closed"] is True

    assert result.text == "Concise backend engineer summary."
    assert result.provider == "gemini"
    assert result.model == "gemini-2.5-flash"
    assert result.input_tokens == 42
    assert result.output_tokens == 18


def test_gemini_does_not_invent_missing_or_invalid_usage_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify missing or non-integer token metadata stays None rather than fabricated."""

    class _FakeModels:
        def generate_content(self, **_kwargs):
            return SimpleNamespace(
                text="Generated output.",
                usage_metadata=SimpleNamespace(
                    prompt_token_count=True,
                    candidates_token_count=-5,
                ),
            )

    class _FakeClient:
        def __init__(self, **_kwargs) -> None:
            self.models = _FakeModels()

    monkeypatch.setattr("app.ai.gemini_provider.genai.Client", _FakeClient)

    provider = GeminiProvider(
        api_key=SecretStr("AIzaTestKey12345"),
        model="gemini-2.5-flash",
        timeout_seconds=10.0,
    )
    result = provider.generate_text(AIGenerationRequest(prompt="Test response."))
    assert result.text == "Generated output."
    assert result.input_tokens is None
    assert result.output_tokens is None


def test_gemini_missing_key_raises_without_invoking_sdk(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify missing credentials fail before creating any SDK client."""

    def _unexpected_client(**_kwargs):
        raise AssertionError("SDK client must not be instantiated without an API key")

    monkeypatch.setattr("app.ai.gemini_provider.genai.Client", _unexpected_client)

    provider = GeminiProvider(api_key=None, model="gemini-2.5-flash", timeout_seconds=15.0)
    with pytest.raises(AIMissingCredentialsError):
        provider.generate_text(AIGenerationRequest(prompt="Test"))


@pytest.mark.parametrize("bad_response", [None, SimpleNamespace(text=None), SimpleNamespace(text="   ")])
def test_gemini_empty_or_malformed_response_raises_service_error(
    monkeypatch: pytest.MonkeyPatch,
    bad_response: object,
) -> None:
    """Verify empty or malformed SDK payloads raise AIServiceError."""

    class _FakeModels:
        def generate_content(self, **_kwargs):
            return bad_response

    class _FakeClient:
        def __init__(self, **_kwargs) -> None:
            self.models = _FakeModels()

    monkeypatch.setattr("app.ai.gemini_provider.genai.Client", _FakeClient)

    provider = GeminiProvider(
        api_key=SecretStr("AIzaTestKey12345"),
        model="gemini-2.5-flash",
        timeout_seconds=15.0,
    )
    with pytest.raises(AIServiceError) as exc_info:
        provider.generate_text(AIGenerationRequest(prompt="Test"))
    assert exc_info.value.status_code == 502


@pytest.mark.parametrize(
    "raised_exc",
    [
        TimeoutError("timed out"),
        httpx.ReadTimeout("read timed out"),
        genai_errors.APIError(504, {"error": {"message": "Deadline exceeded", "status": "DEADLINE_EXCEEDED"}}),
    ],
)
def test_gemini_timeout_errors_map_to_timeout_error(
    monkeypatch: pytest.MonkeyPatch,
    raised_exc: Exception,
) -> None:
    """Verify Python, httpx, and Gemini 504 timeouts map to AITimeoutError (504)."""

    class _FakeModels:
        def generate_content(self, **_kwargs):
            raise raised_exc

    class _FakeClient:
        def __init__(self, **_kwargs) -> None:
            self.models = _FakeModels()

    monkeypatch.setattr("app.ai.gemini_provider.genai.Client", _FakeClient)

    provider = GeminiProvider(
        api_key=SecretStr("AIzaTestKey12345"),
        model="gemini-2.5-flash",
        timeout_seconds=5.0,
    )
    with pytest.raises(AITimeoutError) as exc_info:
        provider.generate_text(AIGenerationRequest(prompt="Test"))
    assert exc_info.value.status_code == 504
    assert exc_info.value.provider == "gemini"


def test_gemini_rate_limit_maps_to_rate_limit_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify HTTP 429 / RESOURCE_EXHAUSTED maps to AIRateLimitError with Retry-After."""
    fake_http_response = SimpleNamespace(headers={"Retry-After": "45"})
    rate_exc = genai_errors.APIError(
        429,
        {"error": {"message": "Quota exceeded", "status": "RESOURCE_EXHAUSTED"}},
        response=fake_http_response,
    )

    class _FakeModels:
        def generate_content(self, **_kwargs):
            raise rate_exc

    class _FakeClient:
        def __init__(self, **_kwargs) -> None:
            self.models = _FakeModels()

    monkeypatch.setattr("app.ai.gemini_provider.genai.Client", _FakeClient)

    provider = GeminiProvider(
        api_key=SecretStr("AIzaTestKey12345"),
        model="gemini-2.5-flash",
        timeout_seconds=15.0,
    )
    with pytest.raises(AIRateLimitError) as exc_info:
        provider.generate_text(AIGenerationRequest(prompt="Test"))
    assert exc_info.value.status_code == 429
    assert exc_info.value.retry_after_seconds == 45
    assert exc_info.value.provider == "gemini"


def test_gemini_general_errors_and_secret_redaction_in_logs(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Verify upstream 500s and unexpected SDK exceptions redact secrets and resume text in logs."""
    secret = "AIzaUltraSecret999"
    resume_snippet = "Confidential Candidate PII John Doe"

    api_500 = genai_errors.APIError(
        500,
        {"error": {"message": f"Backend error for key {secret}", "status": "INTERNAL"}},
    )

    class _FakeModels:
        def generate_content(self, **_kwargs):
            raise api_500

    class _FakeClient:
        def __init__(self, **_kwargs) -> None:
            self.models = _FakeModels()

    monkeypatch.setattr("app.ai.gemini_provider.genai.Client", _FakeClient)

    provider = GeminiProvider(
        api_key=SecretStr(secret),
        model="gemini-2.5-flash",
        timeout_seconds=15.0,
    )
    with caplog.at_level(logging.WARNING, logger="app.ai.gemini_provider"):
        with pytest.raises(AIServiceError) as exc_info:
            provider.generate_text(AIGenerationRequest(prompt=resume_snippet))

    assert exc_info.value.status_code == 502
    assert secret not in str(exc_info.value)
    assert secret not in caplog.text
    assert resume_snippet not in caplog.text


def test_gemini_invalid_model_error_maps_to_configuration_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify HTTP 404 from Gemini API maps to AIConfigurationError."""
    not_found_exc = genai_errors.APIError(
        404,
        {"error": {"message": "Model not found", "status": "NOT_FOUND"}},
    )

    class _FakeModels:
        def generate_content(self, **_kwargs):
            raise not_found_exc

    class _FakeClient:
        def __init__(self, **_kwargs) -> None:
            self.models = _FakeModels()

    monkeypatch.setattr("app.ai.gemini_provider.genai.Client", _FakeClient)

    provider = GeminiProvider(
        api_key=SecretStr("AIzaTestKey12345"),
        model="nonexistent-model",
        timeout_seconds=15.0,
    )
    with pytest.raises(AIConfigurationError) as exc_info:
        provider.generate_text(AIGenerationRequest(prompt="Test"))
    assert exc_info.value.status_code == 503


def test_disabled_provider_does_not_touch_sdk(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify AI_PROVIDER='none' stays deterministic and never invokes google-genai."""

    def _unexpected_client(**_kwargs):
        raise AssertionError("SDK client must not be invoked when AI_PROVIDER=none")

    monkeypatch.setattr("app.ai.gemini_provider.genai.Client", _unexpected_client)

    provider = get_ai_provider(Settings(_env_file=None, AI_PROVIDER="none"))
    assert isinstance(provider, DisabledAIProvider)
    assert provider.is_configured() is False
    with pytest.raises(AIConfigurationError):
        provider.generate_text(AIGenerationRequest(prompt="Test"))
