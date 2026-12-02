from fastapi import APIRouter
from pydantic import BaseModel

from app.core.config import settings

router = APIRouter()


class HealthResponse(BaseModel):
    """Health check response schema."""

    status: str
    application: str
    version: str


@router.get("/health", response_model=HealthResponse, summary="Application health check")
def health_check() -> HealthResponse:
    """Return service health status and application metadata."""
    return HealthResponse(
        status="healthy",
        application=settings.APP_NAME,
        version=settings.APP_VERSION,
    )
