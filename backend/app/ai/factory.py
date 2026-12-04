"""Factory helpers for resolving the active AIProvider from backend settings."""

from app.ai.base import AIProvider, DisabledAIProvider
from app.ai.errors import AIConfigurationError
from app.ai.gemini_provider import GeminiProvider
from app.ai.schemas import AIProviderStatus
from app.core.config import Settings, settings

SUPPORTED_AI_PROVIDERS: frozenset[str] = frozenset({"none", "gemini"})


def get_ai_provider(app_settings: Settings | None = None) -> AIProvider:
    """Instantiate the configured AIProvider without mutating global settings."""
    active_settings = app_settings or settings
    provider_name = (active_settings.AI_PROVIDER or "none").strip().lower()

    if provider_name == "none":
        return DisabledAIProvider()
    if provider_name == "gemini":
        return GeminiProvider(
            api_key=active_settings.GEMINI_API_KEY,
            model=active_settings.GEMINI_MODEL,
            timeout_seconds=active_settings.AI_REQUEST_TIMEOUT,
        )

    raise AIConfigurationError(
        f"Unsupported AI provider configured: {provider_name!r}.",
        provider=provider_name,
    )


def get_ai_provider_status(app_settings: Settings | None = None) -> AIProviderStatus:
    """Return a non-secret summary of AI provider configuration readiness."""
    active_settings = app_settings or settings
    provider = get_ai_provider(active_settings)
    model = provider.model if isinstance(provider, GeminiProvider) else None
    return AIProviderStatus(
        provider=provider.provider_name,
        configured=provider.is_configured(),
        model=model,
        timeout_seconds=active_settings.AI_REQUEST_TIMEOUT,
        fallback_mode="deterministic",
    )
