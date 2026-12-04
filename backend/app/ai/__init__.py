"""Provider-independent AI architecture and configuration package."""

from app.ai.base import AIProvider, DisabledAIProvider
from app.ai.errors import (
    AIConfigurationError,
    AIMissingCredentialsError,
    AIProviderError,
    AIRateLimitError,
    AIServiceError,
    AITimeoutError,
)
from app.ai.factory import SUPPORTED_AI_PROVIDERS, get_ai_provider, get_ai_provider_status
from app.ai.gemini_provider import GeminiProvider
from app.ai.schemas import (
    MAX_AI_PROMPT_CHARS,
    MAX_AI_SYSTEM_INSTRUCTION_CHARS,
    AIGenerationRequest,
    AIGenerationResult,
    AIProviderStatus,
    build_validated_ai_request,
)

__all__ = [
    "AIConfigurationError",
    "AIGenerationRequest",
    "AIGenerationResult",
    "AIMissingCredentialsError",
    "AIProvider",
    "AIProviderError",
    "AIProviderStatus",
    "AIRateLimitError",
    "AIServiceError",
    "AITimeoutError",
    "DisabledAIProvider",
    "GeminiProvider",
    "MAX_AI_PROMPT_CHARS",
    "MAX_AI_SYSTEM_INSTRUCTION_CHARS",
    "SUPPORTED_AI_PROVIDERS",
    "build_validated_ai_request",
    "get_ai_provider",
    "get_ai_provider_status",
]
