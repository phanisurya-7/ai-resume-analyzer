"""Provider-neutral request, response, and status schemas for AI integration."""

from pydantic import BaseModel, Field, field_validator


class AIGenerationRequest(BaseModel):
    """Normalized text-generation request decoupled from any vendor SDK."""

    prompt: str = Field(..., min_length=1, max_length=32000)
    system_instruction: str | None = Field(default=None, max_length=8000)
    temperature: float = Field(default=0.2, ge=0.0, le=1.0)
    max_output_tokens: int = Field(default=1024, ge=1, le=8192)
    response_mime_type: str | None = Field(default=None, max_length=100)
    timeout_seconds: float | None = Field(default=None, gt=0.0, le=120.0)

    @field_validator("prompt")
    @classmethod
    def validate_non_empty_prompt(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("AI prompt must not be empty.")
        return cleaned


class AIGenerationResult(BaseModel):
    """Normalized text-generation result returned by an AIProvider implementation."""

    text: str
    provider: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None


class AIProviderStatus(BaseModel):
    """Non-secret configuration status summary for diagnostics and orchestration."""

    provider: str
    configured: bool
    model: str | None = None
    timeout_seconds: float
    fallback_mode: str = "deterministic"
