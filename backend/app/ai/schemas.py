"""Provider-neutral request, response, and status schemas for AI integration."""

from pydantic import BaseModel, Field, ValidationError, field_validator

MAX_AI_PROMPT_CHARS = 32_000
MAX_AI_SYSTEM_INSTRUCTION_CHARS = 8_000


class AIGenerationRequest(BaseModel):
    """Normalized text-generation request decoupled from any vendor SDK."""

    prompt: str = Field(..., min_length=1, max_length=MAX_AI_PROMPT_CHARS)
    system_instruction: str | None = Field(
        default=None,
        max_length=MAX_AI_SYSTEM_INSTRUCTION_CHARS,
    )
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


def build_validated_ai_request(
    *,
    prompt: str,
    system_instruction: str | None = None,
    temperature: float = 0.2,
    max_output_tokens: int = 1024,
    response_mime_type: str | None = None,
    timeout_seconds: float | None = None,
) -> AIGenerationRequest | None:
    """Validate AI prompt limits before budget reservation or SDK dispatch."""
    if not prompt or not prompt.strip():
        return None
    if len(prompt) > MAX_AI_PROMPT_CHARS:
        return None
    if (
        system_instruction is not None
        and len(system_instruction) > MAX_AI_SYSTEM_INSTRUCTION_CHARS
    ):
        return None

    try:
        return AIGenerationRequest(
            prompt=prompt,
            system_instruction=system_instruction,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
            response_mime_type=response_mime_type,
            timeout_seconds=timeout_seconds,
        )
    except ValidationError:
        return None
