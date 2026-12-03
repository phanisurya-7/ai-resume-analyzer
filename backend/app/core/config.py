from pathlib import Path
from typing import Annotated

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """Application settings loaded from environment variables and .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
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

    # Resume upload configuration
    MAX_UPLOAD_SIZE: int = 5 * 1024 * 1024  # 5 MB in bytes
    ALLOWED_FILE_EXTENSIONS: Annotated[list[str], NoDecode] = [".pdf"]
    UPLOAD_DIR: str = "storage/uploads"

    # Database configuration (defaults to local SQLite; override with PostgreSQL via env)
    DATABASE_URL: str | None = "sqlite:///./storage/ai_resume_analyzer.db"

    # Provider-independent AI configuration (configured in later phases)
    AI_PROVIDER: str = "none"

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def parse_cors_origins(cls, value: str | list[str]) -> list[str]:
        """Support comma-separated origins or a list of origins."""
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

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
    def upload_path(self) -> Path:
        """Resolve local upload directory path outside publicly served frontend assets."""
        configured = Path(self.UPLOAD_DIR)
        if configured.is_absolute():
            return configured
        return BACKEND_DIR / configured


settings = Settings()
