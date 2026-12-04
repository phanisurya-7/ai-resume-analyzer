"""Google Gemini AIProvider adapter powered by the official google-genai SDK."""

import logging

from fastapi import status
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
import httpx
from pydantic import SecretStr

from app.ai.base import AIProvider
from app.ai.errors import (
    AIConfigurationError,
    AIMissingCredentialsError,
    AIRateLimitError,
    AIServiceError,
    AITimeoutError,
)
from app.ai.schemas import AIGenerationRequest, AIGenerationResult

logger = logging.getLogger(__name__)

_BLOCKED_OR_TRUNCATED_FINISH_REASONS: frozenset[str] = frozenset(
    {
        "MAX_TOKENS",
        "SAFETY",
        "RECITATION",
        "PROHIBITED_CONTENT",
        "BLOCKLIST",
        "SPII",
    }
)


def _extract_non_negative_int(value: object) -> int | None:
    """Return integer token counts only when reliably present and non-negative."""
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def _extract_retry_after_seconds(exc: genai_errors.APIError) -> int | None:
    """Parse an integer Retry-After delay from an HTTP response if available."""
    response = getattr(exc, "response", None)
    headers = getattr(response, "headers", None)
    if headers is None:
        return None
    raw_retry = headers.get("retry-after") or headers.get("Retry-After")
    if isinstance(raw_retry, str) and raw_retry.strip().isdigit():
        seconds = int(raw_retry.strip())
        return seconds if seconds > 0 else None
    return None


class GeminiProvider(AIProvider):
    """Primary AI provider adapter for Google Gemini content generation."""

    def __init__(
        self,
        *,
        api_key: SecretStr | None,
        model: str,
        timeout_seconds: float,
    ) -> None:
        self._api_key = api_key
        self._model = model.strip()
        self._timeout_seconds = timeout_seconds

    def __repr__(self) -> str:
        return (
            f"GeminiProvider(model={self._model!r}, "
            f"timeout_seconds={self._timeout_seconds!r}, "
            f"api_key_configured={self.is_configured()})"
        )

    @property
    def provider_name(self) -> str:
        return "gemini"

    @property
    def model(self) -> str:
        return self._model

    @property
    def timeout_seconds(self) -> float:
        return self._timeout_seconds

    def is_configured(self) -> bool:
        if self._api_key is None:
            return False
        return bool(self._api_key.get_secret_value().strip())

    def validate_configuration(self) -> None:
        if not self.is_configured():
            raise AIMissingCredentialsError(
                "Gemini AI provider requires GEMINI_API_KEY to be set in the backend environment.",
                provider=self.provider_name,
            )
        if not self._model:
            raise AIConfigurationError(
                "GEMINI_MODEL must not be empty when AI_PROVIDER='gemini'.",
                provider=self.provider_name,
            )
        if self._timeout_seconds <= 0:
            raise AIConfigurationError(
                "AI_REQUEST_TIMEOUT must be greater than zero.",
                provider=self.provider_name,
            )

    def _build_generation_config(
        self,
        request: AIGenerationRequest,
        timeout_ms: int,
    ) -> genai_types.GenerateContentConfig:
        config_kwargs: dict[str, object] = {
            "temperature": request.temperature,
            "max_output_tokens": request.max_output_tokens,
            "http_options": genai_types.HttpOptions(timeout=timeout_ms),
        }
        if request.system_instruction:
            config_kwargs["system_instruction"] = request.system_instruction
        if request.response_mime_type:
            config_kwargs["response_mime_type"] = request.response_mime_type
        return genai_types.GenerateContentConfig(**config_kwargs)

    def _map_api_error(self, exc: genai_errors.APIError) -> Exception:
        code = getattr(exc, "code", None)
        api_status = getattr(exc, "status", None)

        if code in (408, 504):
            logger.warning("Gemini request timed out (status=%s).", code)
            return AITimeoutError(provider=self.provider_name)

        if code == 429 or api_status == "RESOURCE_EXHAUSTED":
            retry_after = _extract_retry_after_seconds(exc)
            logger.warning("Gemini rate limit reached (status=%s).", code)
            return AIRateLimitError(
                provider=self.provider_name,
                retry_after_seconds=retry_after,
            )

        if code in (400, 404):
            logger.warning("Gemini request configuration rejected (status=%s).", code)
            return AIConfigurationError(
                "Gemini provider configuration or model setting is invalid.",
                provider=self.provider_name,
            )

        logger.warning("Gemini upstream API error (status=%s).", code)
        return AIServiceError(
            "Gemini service request failed.",
            status_code=status.HTTP_502_BAD_GATEWAY,
            provider=self.provider_name,
        )

    def generate_text(self, request: AIGenerationRequest) -> AIGenerationResult:
        """Generate text through the official google-genai SDK with strict validation and error mapping."""
        self.validate_configuration()
        assert self._api_key is not None  # guaranteed by validate_configuration()

        effective_timeout = (
            request.timeout_seconds
            if request.timeout_seconds is not None
            else self._timeout_seconds
        )
        if effective_timeout <= 0:
            raise AIConfigurationError(
                "AI request timeout must be greater than zero.",
                provider=self.provider_name,
            )

        timeout_ms = max(1, int(round(effective_timeout * 1000)))
        client = genai.Client(
            api_key=self._api_key.get_secret_value().strip(),
            http_options=genai_types.HttpOptions(timeout=timeout_ms),
        )
        try:
            response = client.models.generate_content(
                model=self._model,
                contents=request.prompt,
                config=self._build_generation_config(request, timeout_ms),
            )
        except (TimeoutError, httpx.TimeoutException):
            logger.warning("Gemini SDK call timed out after %.2fs.", effective_timeout)
            raise AITimeoutError(provider=self.provider_name) from None
        except genai_errors.APIError as exc:
            raise self._map_api_error(exc) from None
        except Exception as exc:
            logger.warning("Unexpected Gemini client failure (%s).", type(exc).__name__)
            raise AIServiceError(
                "Gemini service request failed unexpectedly.",
                status_code=status.HTTP_502_BAD_GATEWAY,
                provider=self.provider_name,
            ) from None
        finally:
            close_fn = getattr(client, "close", None)
            if callable(close_fn):
                close_fn()

        if response is None:
            raise AIServiceError(
                "Gemini returned an empty or malformed response.",
                status_code=status.HTTP_502_BAD_GATEWAY,
                provider=self.provider_name,
            )

        candidates = getattr(response, "candidates", None)
        if isinstance(candidates, (list, tuple)) and candidates:
            raw_reason = getattr(candidates[0], "finish_reason", None)
            reason_name = str(getattr(raw_reason, "name", raw_reason or "")).upper()
            if "." in reason_name:
                reason_name = reason_name.rsplit(".", 1)[-1]
            if reason_name in _BLOCKED_OR_TRUNCATED_FINISH_REASONS:
                logger.warning("Gemini response stopped early (finish_reason=%s).", reason_name)
                raise AIServiceError(
                    "Gemini response was truncated or blocked before completion.",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    provider=self.provider_name,
                )

        try:
            raw_text = getattr(response, "text", None)
        except Exception:
            raw_text = None

        if not isinstance(raw_text, str) or not raw_text.strip():
            raise AIServiceError(
                "Gemini returned an empty or malformed response.",
                status_code=status.HTTP_502_BAD_GATEWAY,
                provider=self.provider_name,
            )

        usage = getattr(response, "usage_metadata", None)
        input_tokens = _extract_non_negative_int(getattr(usage, "prompt_token_count", None))
        output_tokens = _extract_non_negative_int(getattr(usage, "candidates_token_count", None))

        return AIGenerationResult(
            text=raw_text.strip(),
            provider=self.provider_name,
            model=self._model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )
