"""Abstract provider interface and offline fallback provider."""

from abc import ABC, abstractmethod

from app.ai.errors import AIConfigurationError
from app.ai.schemas import AIGenerationRequest, AIGenerationResult


class AIProvider(ABC):
    """Base contract for pluggable LLM providers used for content generation."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Canonical lowercase identifier of the provider (e.g. 'gemini', 'none')."""

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True when the provider has all required settings and credentials."""

    @abstractmethod
    def validate_configuration(self) -> None:
        """Raise an explicit configuration/credentials error if not ready to execute."""

    @abstractmethod
    def generate_text(self, request: AIGenerationRequest) -> AIGenerationResult:
        """Execute a provider-agnostic text generation request."""


class DisabledAIProvider(AIProvider):
    """Default no-op provider used when AI_PROVIDER='none'."""

    @property
    def provider_name(self) -> str:
        return "none"

    def is_configured(self) -> bool:
        return False

    def validate_configuration(self) -> None:
        raise AIConfigurationError(
            "AI generation is currently disabled (AI_PROVIDER=none).",
            provider=self.provider_name,
        )

    def generate_text(self, request: AIGenerationRequest) -> AIGenerationResult:
        self.validate_configuration()
        raise AIConfigurationError(
            "AI generation is currently disabled (AI_PROVIDER=none).",
            provider=self.provider_name,
        )
