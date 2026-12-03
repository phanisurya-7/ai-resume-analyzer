"""Shared FastAPI v1 endpoint response schemas."""

from pydantic import BaseModel


class ErrorDetailResponse(BaseModel):
    """Standard FastAPI error payload."""

    detail: str
