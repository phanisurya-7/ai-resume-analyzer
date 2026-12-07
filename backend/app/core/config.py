import ipaddress
import json
from pathlib import Path
from typing import Annotated

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env file."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    # Application metadata
    APP_NAME: str = "AI Resume Analyzer"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False

    # API configuration
    API_V1_PREFIX: str = "/api/v1"

    # Frontend & CORS configuration
    FRONTEND_URL: str = "http://localhost:5173"
    CORS_ORIGINS: Annotated[list[str], NoDecode] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    # Resume upload & extraction guardrails
    MAX_UPLOAD_SIZE: int = 5 * 1024 * 1024  # 5 MB in bytes
    MAX_PDF_PAGES: int = 15
    MAX_EXTRACTED_TEXT_CHARS: int = 100_000
    MAX_REGISTRY_ENTRIES: int = 500
    ALLOWED_FILE_EXTENSIONS: Annotated[list[str], NoDecode] = [".pdf"]
    UPLOAD_DIR: str = "storage/uploads"
    PDF_RETENTION_DAYS: int = 0

    # Database configuration (defaults to local SQLite; override with PostgreSQL via env)
    DATABASE_URL: str | None = "sqlite:///./storage/ai_resume_analyzer.db"

    # Provider-independent AI configuration (backend-only secrets; deterministic mode when "none")
    AI_PROVIDER: str = "none"
    GEMINI_API_KEY: SecretStr | None = None
    GEMINI_MODEL: str = "gemini-2.5-flash"
    AI_REQUEST_TIMEOUT: float = 15.0
    MAX_AI_BULLETS_PER_REQUEST: int = 25
    AI_DAILY_MAX_REQUESTS: int = 50
    AI_TAILOR_CACHE_TTL_SECONDS: int = 3600

    # Rate limiting & trusted proxy configuration
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_API_PER_IP_PER_MINUTE: int = 60
    RATE_LIMIT_UPLOAD_PER_IP_PER_HOUR: int = 10
    RATE_LIMIT_UPLOAD_PER_IP_PER_DAY: int = 20
    RATE_LIMIT_AI_PER_IP_PER_HOUR: int = 10
    RATE_LIMIT_AI_PER_IP_PER_DAY: int = 25
    TRUSTED_PROXY_IPS: Annotated[list[str], NoDecode] = []
    TRUSTED_PROXY_HOPS: int = 0
    RATE_LIMIT_HASH_SALT: SecretStr | None = None

    @field_validator("AI_PROVIDER", mode="before")
    @classmethod
    def parse_ai_provider(cls, value: str | None) -> str:
        """Normalize AI_PROVIDER and validate against supported providers."""
        if value is None:
            return "none"
        normalized = str(value).strip().lower() or "none"
        if normalized not in {"none", "gemini"}:
            raise ValueError(
                f"Unsupported AI_PROVIDER {normalized!r}. Expected 'none' or 'gemini'."
            )
        return normalized

    @field_validator("GEMINI_API_KEY", mode="before")
    @classmethod
    def parse_gemini_api_key(cls, value: SecretStr | str | None) -> SecretStr | None:
        """Normalize empty/whitespace API keys to None while keeping secrets wrapped."""
        if value is None:
            return None
        raw = value.get_secret_value() if isinstance(value, SecretStr) else str(value)
        cleaned = raw.strip()
        if not cleaned:
            return None
        return SecretStr(cleaned)

    @field_validator("GEMINI_MODEL", mode="before")
    @classmethod
    def parse_gemini_model(cls, value: str | None) -> str:
        """Ensure GEMINI_MODEL is a non-empty model identifier."""
        cleaned = (value or "").strip()
        if not cleaned:
            raise ValueError("GEMINI_MODEL must not be empty.")
        return cleaned

    @field_validator(
        "MAX_PDF_PAGES",
        "MAX_EXTRACTED_TEXT_CHARS",
        "MAX_REGISTRY_ENTRIES",
        "MAX_AI_BULLETS_PER_REQUEST",
        "AI_DAILY_MAX_REQUESTS",
        "AI_TAILOR_CACHE_TTL_SECONDS",
        "RATE_LIMIT_API_PER_IP_PER_MINUTE",
        "RATE_LIMIT_UPLOAD_PER_IP_PER_HOUR",
        "RATE_LIMIT_UPLOAD_PER_IP_PER_DAY",
        "RATE_LIMIT_AI_PER_IP_PER_HOUR",
        "RATE_LIMIT_AI_PER_IP_PER_DAY",
    )
    @classmethod
    def validate_positive_limits(cls, value: int) -> int:
        """Ensure upload, extraction, registry, rate-limit, and AI limits are positive integers."""
        if isinstance(value, bool) or value <= 0:
            raise ValueError("Configured guardrail and rate-limit values must be positive integers.")
        return value

    @field_validator("PDF_RETENTION_DAYS", mode="before")
    @classmethod
    def validate_pdf_retention_days(cls, value: int | str) -> int:
        """Ensure PDF_RETENTION_DAYS is a non-negative integer (0 disables automatic deletion)."""
        if isinstance(value, bool):
            raise ValueError("PDF_RETENTION_DAYS must be a non-negative integer, not a boolean.")
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                raise ValueError("PDF_RETENTION_DAYS must be a non-negative integer.")
            try:
                parsed = int(stripped)
            except ValueError as exc:
                raise ValueError("PDF_RETENTION_DAYS must be a non-negative integer.") from exc
        elif isinstance(value, int):
            parsed = value
        else:
            raise ValueError("PDF_RETENTION_DAYS must be a non-negative integer.")
        if parsed < 0:
            raise ValueError("PDF_RETENTION_DAYS must be a non-negative integer.")
        return parsed

    @field_validator("TRUSTED_PROXY_HOPS")
    @classmethod
    def validate_trusted_proxy_hops(cls, value: int) -> int:
        """Ensure TRUSTED_PROXY_HOPS is a non-negative integer."""
        if isinstance(value, bool) or value < 0:
            raise ValueError("TRUSTED_PROXY_HOPS must be a non-negative integer.")
        return value

    @field_validator("TRUSTED_PROXY_IPS", mode="before")
    @classmethod
    def parse_trusted_proxy_ips(cls, value: str | list[str] | None) -> list[str]:
        """Parse and validate comma-separated or list IP/CIDR strings for trusted proxies."""
        if value is None:
            return []
        raw_items = (
            [item.strip() for item in value.split(",") if item.strip()]
            if isinstance(value, str)
            else [str(item).strip() for item in value if str(item).strip()]
        )
        normalized: list[str] = []
        for item in raw_items:
            try:
                network = ipaddress.ip_network(item, strict=False)
            except ValueError as exc:
                raise ValueError(f"Invalid trusted proxy IP or CIDR entry: {item!r}.") from exc
            canonical = str(network)
            if canonical not in normalized:
                normalized.append(canonical)
        return normalized

    @field_validator("RATE_LIMIT_HASH_SALT", mode="before")
    @classmethod
    def parse_rate_limit_hash_salt(cls, value: SecretStr | str | None) -> SecretStr | None:
        """Normalize empty/whitespace salt strings to None while masking non-empty salts."""
        if value is None:
            return None
        raw = value.get_secret_value() if isinstance(value, SecretStr) else str(value)
        cleaned = raw.strip()
        if not cleaned:
            return None
        return SecretStr(cleaned)

    @model_validator(mode="after")
    def validate_rate_limit_security(self) -> "Settings":
        """Enforce strong salt requirements in production and consistent proxy settings."""
        if self.TRUSTED_PROXY_HOPS > 0 and not self.TRUSTED_PROXY_IPS:
            raise ValueError(
                "TRUSTED_PROXY_IPS must be configured when TRUSTED_PROXY_HOPS is greater than 0."
            )

        env_name = self.ENVIRONMENT.strip().lower()
        if self.RATE_LIMIT_ENABLED and env_name in {"production", "prod", "staging"}:
            salt_val = (
                self.RATE_LIMIT_HASH_SALT.get_secret_value().strip()
                if self.RATE_LIMIT_HASH_SALT is not None
                else ""
            )
            weak_placeholders = {"change-me", "changeme", "your-salt-here", "replace-me"}
            if len(salt_val) < 16 or salt_val.lower() in weak_placeholders:
                raise ValueError(
                    "RATE_LIMIT_HASH_SALT must be explicitly configured with at least 16 "
                    "characters when RATE_LIMIT_ENABLED is true in production."
                )
        return self

    @field_validator("AI_REQUEST_TIMEOUT")
    @classmethod
    def validate_ai_request_timeout(cls, value: float) -> float:
        """Ensure AI request timeout stays within safe operational bounds."""
        if value <= 0 or value > 120.0:
            raise ValueError("AI_REQUEST_TIMEOUT must be greater than 0 and at most 120 seconds.")
        return value

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: object) -> list[str]:
        """Support JSON array strings, comma-separated strings, or a list of origin strings."""
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped:
                return []
            if stripped.startswith("[") or stripped.startswith("{"):
                try:
                    parsed = json.loads(stripped)
                except json.JSONDecodeError as exc:
                    raise ValueError(
                        "CORS_ORIGINS must be a valid JSON array of origin strings or a comma-separated string."
                    ) from exc
                if not isinstance(parsed, list) or not all(
                    isinstance(item, str) for item in parsed
                ):
                    raise ValueError("CORS_ORIGINS JSON value must be a list of strings.")
                raw_items = parsed
            else:
                raw_items = stripped.split(",")
        elif isinstance(value, list):
            if not all(isinstance(item, str) for item in value):
                raise ValueError("CORS_ORIGINS must be a list of origin strings.")
            raw_items = value
        else:
            raise ValueError(
                "CORS_ORIGINS must be a list of origin strings or a comma-separated string."
            )

        cleaned = [item.strip() for item in raw_items if item.strip()]
        if any(origin == "*" for origin in cleaned):
            raise ValueError("Wildcard '*' origin is not permitted in CORS_ORIGINS.")
        return cleaned

    @field_validator("ALLOWED_FILE_EXTENSIONS", mode="before")
    @classmethod
    def parse_allowed_extensions(cls, value: str | list[str]) -> list[str]:
        """Normalize comma-separated or list extensions to lowercase dot-prefixed form."""
        raw_items = (
            [item.strip() for item in value.split(",") if item.strip()]
            if isinstance(value, str)
            else list(value)
        )
        normalized: list[str] = []
        for item in raw_items:
            ext = item.lower()
            if not ext.startswith("."):
                ext = f".{ext}"
            if ext not in normalized:
                normalized.append(ext)
        return normalized

    @property
    def cors_origins_list(self) -> list[str]:
        """Return deduplicated CORS origins including FRONTEND_URL."""
        origins = list(self.CORS_ORIGINS)
        if self.FRONTEND_URL and self.FRONTEND_URL not in origins:
            origins.append(self.FRONTEND_URL)
        return origins

    @property
    def is_gemini_configured(self) -> bool:
        """Return True when Gemini is selected and a non-empty backend API key is present."""
        return (
            self.AI_PROVIDER == "gemini"
            and self.GEMINI_API_KEY is not None
            and bool(self.GEMINI_API_KEY.get_secret_value().strip())
        )

    @property
    def upload_path(self) -> Path:
        """Resolve local upload directory path outside publicly served frontend assets."""
        configured = Path(self.UPLOAD_DIR)
        if configured.is_absolute():
            return configured
        return BACKEND_DIR / configured


settings = Settings()
