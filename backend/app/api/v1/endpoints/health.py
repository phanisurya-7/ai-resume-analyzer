from typing import Literal

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.core.config import settings
import app.db.session as db_session

router = APIRouter()


class HealthResponse(BaseModel):
    """Liveness check response schema."""

    status: str
    application: str
    version: str


class ReadinessResponse(BaseModel):
    """Database and service readiness response schema."""

    status: Literal["ready", "not_ready"]
    application: str
    version: str
    database: Literal["ready", "not_configured", "invalid_configuration", "unavailable"]
    detail: str | None = None


@router.get("/health", response_model=HealthResponse, summary="Application liveness check")
def health_check() -> HealthResponse:
    """Return process liveness metadata without requiring database connectivity."""
    return HealthResponse(
        status="healthy",
        application=settings.APP_NAME,
        version=settings.APP_VERSION,
    )


@router.get(
    "/health/ready",
    response_model=ReadinessResponse,
    responses={
        503: {
            "model": ReadinessResponse,
            "description": "Database is unconfigured, misconfigured, or unreachable.",
        }
    },
    summary="Application database readiness check",
)
def readiness_check() -> ReadinessResponse | JSONResponse:
    """Verify configured database reachability via SELECT 1 without exposing secrets."""
    db_state = db_session.ping_database_readiness()
    if db_state == "ready":
        return ReadinessResponse(
            status="ready",
            application=settings.APP_NAME,
            version=settings.APP_VERSION,
            database="ready",
        )

    detail_map = {
        "not_configured": "Database persistence is not configured.",
        "invalid_configuration": "Database configuration is invalid.",
        "unavailable": "Database is temporarily unavailable.",
    }
    payload = ReadinessResponse(
        status="not_ready",
        application=settings.APP_NAME,
        version=settings.APP_VERSION,
        database=db_state,  # type: ignore[arg-type]
        detail=detail_map.get(db_state, "Database is temporarily unavailable."),
    )
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content=payload.model_dump(),
    )
