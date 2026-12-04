"""Provider-independent AI exception hierarchy with secret-safe error details."""

from fastapi import status


class AIProviderError(Exception):
    """Base error raised by AI providers with safe HTTP-ready metadata."""

    def __init__(
        self,
        detail: str,
        *,
        status_code: int = status.HTTP_503_SERVICE_UNAVAILABLE,
        provider: str | None = None,
        retry_after_seconds: int | None = None,
    ) -> None:
        self.detail = detail
        self.status_code = status_code
        self.provider = provider
        self.retry_after_seconds = retry_after_seconds
        super().__init__(detail)


class AIConfigurationError(AIProviderError):
    """Raised when the configured AI provider or model settings are invalid or disabled."""

    def __init__(
        self,
        detail: str,
        *,
        status_code: int = status.HTTP_503_SERVICE_UNAVAILABLE,
        provider: str | None = None,
    ) -> None:
        super().__init__(detail, status_code=status_code, provider=provider)


class AIMissingCredentialsError(AIConfigurationError):
    """Raised when required backend-only provider credentials are missing or blank."""

    def __init__(
        self,
        detail: str = "AI provider credentials are not configured on the server.",
        *,
        provider: str | None = None,
    ) -> None:
        super().__init__(
            detail,
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            provider=provider,
        )


class AITimeoutError(AIProviderError):
    """Raised when an upstream AI generation request exceeds the configured timeout."""

    def __init__(
        self,
        detail: str = "The AI service timed out while generating a response.",
        *,
        provider: str | None = None,
    ) -> None:
        super().__init__(
            detail,
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            provider=provider,
        )


class AIRateLimitError(AIProviderError):
    """Raised when an AI provider rate limit or quota guard is triggered."""

    def __init__(
        self,
        detail: str = "AI generation is temporarily rate-limited. Please try again later.",
        *,
        provider: str | None = None,
        retry_after_seconds: int | None = None,
    ) -> None:
        super().__init__(
            detail,
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            provider=provider,
            retry_after_seconds=retry_after_seconds,
        )


class AIServiceError(AIProviderError):
    """Raised when an upstream AI service call fails or returns unusable output."""

    def __init__(
        self,
        detail: str = "The upstream AI service failed to complete the request.",
        *,
        status_code: int = status.HTTP_502_BAD_GATEWAY,
        provider: str | None = None,
    ) -> None:
        super().__init__(detail, status_code=status_code, provider=provider)
