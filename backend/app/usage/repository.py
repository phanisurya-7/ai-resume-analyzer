"""Concurrency-safe repository for rate limits, daily AI usage, and tailoring cache."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import hashlib
import logging
import re

from fastapi import status
from pydantic import ValidationError
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.base import utc_now
from app.models.usage import AiDailyUsage, AiTailorCache, ApiRateLimitCounter
from app.tailoring.schemas import TailoredResumeData

logger = logging.getLogger(__name__)

_SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")
TAILOR_CACHE_SCHEMA_VERSION = "v1"


class UsagePersistenceError(Exception):
    """Raised when persistent usage tracking or budget storage is unavailable."""

    def __init__(
        self,
        detail: str = "Usage tracking storage is temporarily unavailable.",
        *,
        status_code: int = status.HTTP_503_SERVICE_UNAVAILABLE,
    ) -> None:
        self.detail = detail
        self.status_code = status_code
        super().__init__(detail)


@dataclass(frozen=True)
class RateLimitCheckResult:
    """Outcome of an atomic per-window rate-limit increment."""

    allowed: bool
    current_count: int
    limit: int
    remaining: int


@dataclass(frozen=True)
class DailyBudgetReservation:
    """Outcome of an atomic daily AI request reservation."""

    reserved: bool
    usage_date: date
    request_count: int
    daily_limit: int
    remaining_requests: int


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _normalize_token_count(value: int | None) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return 0
    return value


def _dialect_insert(db: Session, model: type):
    dialect_name = db.bind.dialect.name if db.bind is not None else "sqlite"
    if dialect_name == "postgresql":
        return pg_insert(model)
    return sqlite_insert(model)


def _require_db(db: Session | None) -> Session:
    if db is None:
        raise UsagePersistenceError()
    return db


def increment_rate_limit_counter(
    db: Session | None,
    *,
    scope: str,
    subject_hash: str,
    window_key: str,
    limit: int,
    expires_at: datetime,
    commit: bool = True,
) -> RateLimitCheckResult:
    """Atomically increment a fixed-window rate-limit counter if below ``limit``."""
    session = _require_db(db)
    if limit <= 0:
        raise ValueError("limit must be a positive integer.")
    if not scope.strip() or not subject_hash.strip() or not window_key.strip():
        raise ValueError("scope, subject_hash, and window_key must be non-empty.")

    now = utc_now()
    expires_utc = _as_utc(expires_at)

    try:
        insert_fn = _dialect_insert(session, ApiRateLimitCounter)
        stmt = (
            insert_fn.values(
                scope=scope.strip(),
                subject_hash=subject_hash.strip(),
                window_key=window_key.strip(),
                request_count=1,
                expires_at=expires_utc,
                created_at=now,
                updated_at=now,
            )
            .on_conflict_do_update(
                index_elements=["scope", "subject_hash", "window_key"],
                set_={
                    "request_count": ApiRateLimitCounter.request_count + 1,
                    "expires_at": expires_utc,
                    "updated_at": now,
                },
                where=(ApiRateLimitCounter.request_count + 1 <= limit),
            )
            .returning(ApiRateLimitCounter.request_count)
        )
        new_count = session.scalar(stmt)
        if new_count is not None:
            if commit:
                session.commit()
            return RateLimitCheckResult(
                allowed=True,
                current_count=int(new_count),
                limit=limit,
                remaining=max(0, limit - int(new_count)),
            )

        existing_count = session.scalar(
            select(ApiRateLimitCounter.request_count).where(
                ApiRateLimitCounter.scope == scope.strip(),
                ApiRateLimitCounter.subject_hash == subject_hash.strip(),
                ApiRateLimitCounter.window_key == window_key.strip(),
            )
        )
        if commit:
            session.commit()
        resolved_count = int(existing_count) if existing_count is not None else limit
        return RateLimitCheckResult(
            allowed=False,
            current_count=resolved_count,
            limit=limit,
            remaining=0,
        )
    except SQLAlchemyError:
        session.rollback()
        logger.warning("Database error while incrementing rate limit counter.")
        raise UsagePersistenceError() from None


def reserve_daily_ai_request(
    db: Session | None,
    *,
    daily_limit: int | None = None,
    usage_date: date | None = None,
    requests_to_reserve: int = 1,
) -> DailyBudgetReservation:
    """Atomically reserve ``requests_to_reserve`` slots against today's global AI budget."""
    session = _require_db(db)
    effective_limit = (
        daily_limit if daily_limit is not None else settings.AI_DAILY_MAX_REQUESTS
    )
    if effective_limit <= 0:
        raise ValueError("daily_limit must be a positive integer.")
    if requests_to_reserve <= 0:
        raise ValueError("requests_to_reserve must be a positive integer.")

    target_date = usage_date if usage_date is not None else utc_now().date()
    now = utc_now()

    try:
        if requests_to_reserve > effective_limit:
            existing = session.scalar(
                select(AiDailyUsage.request_count).where(
                    AiDailyUsage.usage_date == target_date
                )
            )
            current = int(existing) if existing is not None else 0
            return DailyBudgetReservation(
                reserved=False,
                usage_date=target_date,
                request_count=current,
                daily_limit=effective_limit,
                remaining_requests=max(0, effective_limit - current),
            )

        insert_fn = _dialect_insert(session, AiDailyUsage)
        stmt = (
            insert_fn.values(
                usage_date=target_date,
                request_count=requests_to_reserve,
                input_tokens=0,
                output_tokens=0,
                updated_at=now,
            )
            .on_conflict_do_update(
                index_elements=["usage_date"],
                set_={
                    "request_count": AiDailyUsage.request_count + requests_to_reserve,
                    "updated_at": now,
                },
                where=(AiDailyUsage.request_count + requests_to_reserve <= effective_limit),
            )
            .returning(AiDailyUsage.request_count)
        )
        new_count = session.scalar(stmt)
        if new_count is not None:
            session.commit()
            return DailyBudgetReservation(
                reserved=True,
                usage_date=target_date,
                request_count=int(new_count),
                daily_limit=effective_limit,
                remaining_requests=max(0, effective_limit - int(new_count)),
            )

        existing_count = session.scalar(
            select(AiDailyUsage.request_count).where(
                AiDailyUsage.usage_date == target_date
            )
        )
        session.commit()
        current = int(existing_count) if existing_count is not None else effective_limit
        return DailyBudgetReservation(
            reserved=False,
            usage_date=target_date,
            request_count=current,
            daily_limit=effective_limit,
            remaining_requests=max(0, effective_limit - current),
        )
    except SQLAlchemyError:
        session.rollback()
        logger.warning("Database error while reserving daily AI request quota.")
        raise UsagePersistenceError() from None


def record_ai_token_usage(
    db: Session | None,
    *,
    usage_date: date,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
) -> AiDailyUsage | None:
    """Accumulate verified token counts onto an existing or new daily ledger row."""
    session = _require_db(db)
    safe_in = _normalize_token_count(input_tokens)
    safe_out = _normalize_token_count(output_tokens)
    if safe_in == 0 and safe_out == 0:
        try:
            return session.get(AiDailyUsage, usage_date)
        except SQLAlchemyError:
            session.rollback()
            logger.warning("Database error while reading daily AI usage row.")
            raise UsagePersistenceError() from None

    now = utc_now()
    try:
        insert_fn = _dialect_insert(session, AiDailyUsage)
        stmt = (
            insert_fn.values(
                usage_date=usage_date,
                request_count=0,
                input_tokens=safe_in,
                output_tokens=safe_out,
                updated_at=now,
            )
            .on_conflict_do_update(
                index_elements=["usage_date"],
                set_={
                    "input_tokens": AiDailyUsage.input_tokens + safe_in,
                    "output_tokens": AiDailyUsage.output_tokens + safe_out,
                    "updated_at": now,
                },
            )
            .returning(AiDailyUsage)
        )
        row = session.scalar(stmt)
        session.commit()
        return row
    except SQLAlchemyError:
        session.rollback()
        logger.warning("Database error while recording AI token usage.")
        raise UsagePersistenceError() from None


def build_tailor_cache_key(
    *,
    resume_id: str,
    job_description_text: str,
    ai_provider: str,
    model: str,
    resume_content_fingerprint: str = "",
    prompt_version: str = TAILOR_CACHE_SCHEMA_VERSION,
) -> str:
    """Compute a 64-character SHA-256 cache digest without retaining raw resume or JD text."""
    normalized_jd = " ".join(job_description_text.split()).strip()
    normalized_provider = ai_provider.strip().lower()
    normalized_model = model.strip()
    normalized_content = resume_content_fingerprint.strip()
    normalized_version = prompt_version.strip() or TAILOR_CACHE_SCHEMA_VERSION
    fingerprint = (
        f"{normalized_version}|{resume_id}|{normalized_content}|"
        f"{normalized_provider}|{normalized_model}|{normalized_jd}"
    )
    return hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()


def set_cached_tailoring(
    db: Session | None,
    *,
    cache_key: str,
    payload: TailoredResumeData,
    ttl_seconds: int | None = None,
) -> AiTailorCache:
    """Validate and persist a tailored resume payload under its SHA-256 key."""
    session = _require_db(db)
    if not _SHA256_HEX_RE.match(cache_key):
        raise ValueError("cache_key must be a 64-character lowercase SHA-256 hex digest.")

    effective_ttl = (
        ttl_seconds if ttl_seconds is not None else settings.AI_TAILOR_CACHE_TTL_SECONDS
    )
    if effective_ttl <= 0:
        raise ValueError("ttl_seconds must be a positive integer.")

    validated = TailoredResumeData.model_validate(payload)
    now = utc_now()
    expires_at = now + timedelta(seconds=effective_ttl)

    try:
        insert_fn = _dialect_insert(session, AiTailorCache)
        stmt = (
            insert_fn.values(
                cache_key=cache_key,
                payload_json=validated.model_dump(mode="json"),
                expires_at=expires_at,
                created_at=now,
            )
            .on_conflict_do_update(
                index_elements=["cache_key"],
                set_={
                    "payload_json": validated.model_dump(mode="json"),
                    "expires_at": expires_at,
                },
            )
            .returning(AiTailorCache)
        )
        row = session.scalar(stmt)
        session.commit()
        assert row is not None
        return row
    except SQLAlchemyError:
        session.rollback()
        logger.warning("Database error while storing tailoring cache entry.")
        raise UsagePersistenceError() from None


def get_cached_tailoring(
    db: Session | None,
    *,
    cache_key: str,
    now: datetime | None = None,
) -> TailoredResumeData | None:
    """Retrieve a non-expired, schema-validated tailoring entry by SHA-256 key."""
    session = _require_db(db)
    if not _SHA256_HEX_RE.match(cache_key):
        return None

    current_time = _as_utc(now) if now is not None else utc_now()
    try:
        row = session.get(AiTailorCache, cache_key)
    except SQLAlchemyError:
        session.rollback()
        logger.warning("Database error while retrieving tailoring cache entry.")
        raise UsagePersistenceError() from None

    if row is None or _as_utc(row.expires_at) <= current_time:
        return None

    try:
        return TailoredResumeData.model_validate(row.payload_json)
    except ValidationError:
        logger.warning("Ignored invalid cached tailoring payload.")
        return None


def prune_expired_rate_limit_counters(
    db: Session | None,
    *,
    now: datetime | None = None,
) -> int:
    """Delete expired rate-limit counter rows and return the number deleted."""
    session = _require_db(db)
    cutoff = _as_utc(now) if now is not None else utc_now()
    try:
        result = session.execute(
            delete(ApiRateLimitCounter).where(ApiRateLimitCounter.expires_at <= cutoff)
        )
        session.commit()
        return int(result.rowcount or 0)
    except SQLAlchemyError:
        session.rollback()
        logger.warning("Database error while pruning expired rate-limit counters.")
        raise UsagePersistenceError() from None


def prune_expired_tailor_cache(
    db: Session | None,
    *,
    now: datetime | None = None,
) -> int:
    """Delete expired tailoring cache rows and return the number deleted."""
    session = _require_db(db)
    cutoff = _as_utc(now) if now is not None else utc_now()
    try:
        result = session.execute(
            delete(AiTailorCache).where(AiTailorCache.expires_at <= cutoff)
        )
        session.commit()
        return int(result.rowcount or 0)
    except SQLAlchemyError:
        session.rollback()
        logger.warning("Database error while pruning expired tailoring cache entries.")
        raise UsagePersistenceError() from None
