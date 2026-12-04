"""Database-backed UTC fixed-window rate-limiting service and FastAPI dependencies."""

from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
import math
from typing import Literal

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings, settings
from app.db.base import utc_now
from app.db.session import get_optional_db
from app.usage.ip_resolver import InvalidClientIPError, resolve_client_ip_hash
from app.usage.repository import (
    UsagePersistenceError,
    increment_rate_limit_counter,
    prune_expired_rate_limit_counters,
)

logger = logging.getLogger(__name__)

WindowUnit = Literal["minute", "hour", "day"]


@dataclass(frozen=True)
class RateLimitRule:
    """Single fixed-window rate-limit rule."""

    scope: str
    window_unit: WindowUnit
    limit: int


def _compute_window_bounds(
    now: datetime,
    unit: WindowUnit,
) -> tuple[str, datetime, int]:
    """Compute UTC window key, expiration timestamp, and Retry-After seconds."""
    if unit == "minute":
        start = now.replace(second=0, microsecond=0)
        reset_at = start + timedelta(minutes=1)
        expires_at = start + timedelta(minutes=2)
        key = start.strftime("%Y%m%d%H%M")
    elif unit == "hour":
        start = now.replace(minute=0, second=0, microsecond=0)
        reset_at = start + timedelta(hours=1)
        expires_at = start + timedelta(hours=2)
        key = start.strftime("%Y%m%d%H")
    else:
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        reset_at = start + timedelta(days=1)
        expires_at = start + timedelta(days=2)
        key = start.strftime("%Y%m%d")

    retry_after = max(1, math.ceil((reset_at - now).total_seconds()))
    return key, expires_at, retry_after


def enforce_rate_limit_rules(
    request: Request,
    db: Session | None,
    rules: tuple[RateLimitRule, ...],
    *,
    app_settings: Settings | None = None,
) -> None:
    """Enforce one or more rate-limit rules atomically, failing closed on DB errors."""
    active_settings = app_settings or settings
    if not active_settings.RATE_LIMIT_ENABLED:
        return

    if db is None:
        logger.warning("Rate limiting unavailable because database session is not configured.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service is temporarily unavailable. Please try again later.",
        )

    try:
        subject_hash = resolve_client_ip_hash(request, app_settings=active_settings)
    except InvalidClientIPError:
        logger.warning("Rejected request due to malformed or ambiguous client proxy headers.")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid client request headers.",
        ) from None
    except ValueError:
        logger.warning("Rate limiting salt configuration error.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service is temporarily unavailable. Please try again later.",
        ) from None

    now = utc_now()
    first_window_hit = False

    try:
        for rule in rules:
            window_key, expires_at, retry_after = _compute_window_bounds(now, rule.window_unit)
            result = increment_rate_limit_counter(
                db,
                scope=rule.scope,
                subject_hash=subject_hash,
                window_key=window_key,
                limit=rule.limit,
                expires_at=expires_at,
                commit=False,
            )
            if result.current_count == 1 and result.allowed:
                first_window_hit = True
            if not result.allowed:
                db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded. Please wait before trying again.",
                    headers={"Retry-After": str(retry_after)},
                )

        db.commit()
    except HTTPException:
        raise
    except UsagePersistenceError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail="Service is temporarily unavailable. Please try again later.",
        ) from None
    except SQLAlchemyError:
        db.rollback()
        logger.warning("Database error while committing rate limit transaction.")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Service is temporarily unavailable. Please try again later.",
        ) from None

    if first_window_hit:
        try:
            prune_expired_rate_limit_counters(db, now=now)
        except UsagePersistenceError:
            pass


def enforce_general_api_rate_limit(
    request: Request,
    db: Session | None = Depends(get_optional_db),
) -> None:
    """Apply the per-IP general API per-minute limit."""
    enforce_rate_limit_rules(
        request,
        db,
        (
            RateLimitRule(
                scope="api_general",
                window_unit="minute",
                limit=settings.RATE_LIMIT_API_PER_IP_PER_MINUTE,
            ),
        ),
    )


def enforce_upload_rate_limit(
    request: Request,
    db: Session | None = Depends(get_optional_db),
) -> None:
    """Apply hourly and daily per-IP limits on resume PDF uploads."""
    enforce_rate_limit_rules(
        request,
        db,
        (
            RateLimitRule(
                scope="upload_hourly",
                window_unit="hour",
                limit=settings.RATE_LIMIT_UPLOAD_PER_IP_PER_HOUR,
            ),
            RateLimitRule(
                scope="upload_daily",
                window_unit="day",
                limit=settings.RATE_LIMIT_UPLOAD_PER_IP_PER_DAY,
            ),
        ),
    )


def enforce_ai_rate_limit(
    request: Request,
    db: Session | None = Depends(get_optional_db),
) -> None:
    """Apply hourly and daily per-IP limits on AI-enabled tailoring requests."""
    enforce_rate_limit_rules(
        request,
        db,
        (
            RateLimitRule(
                scope="ai_tailor_hourly",
                window_unit="hour",
                limit=settings.RATE_LIMIT_AI_PER_IP_PER_HOUR,
            ),
            RateLimitRule(
                scope="ai_tailor_daily",
                window_unit="day",
                limit=settings.RATE_LIMIT_AI_PER_IP_PER_DAY,
            ),
        ),
    )
