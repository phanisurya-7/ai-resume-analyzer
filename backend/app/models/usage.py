"""SQLAlchemy ORM models for atomic rate limits, daily AI usage, and tailoring cache."""

from datetime import date, datetime
import uuid

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    DateTime,
    Index,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, utc_now


class ApiRateLimitCounter(Base):
    """Persistent fixed-window rate-limit counter keyed by hashed client identity."""

    __tablename__ = "api_rate_limit_counters"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    scope: Mapped[str] = mapped_column(String(50), nullable=False)
    subject_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    window_key: Mapped[str] = mapped_column(String(64), nullable=False)
    request_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )

    __table_args__ = (
        UniqueConstraint(
            "scope",
            "subject_hash",
            "window_key",
            name="uq_rate_limit_scope_subject_window",
        ),
        CheckConstraint("request_count >= 0", name="ck_rate_limit_request_count_nonneg"),
        Index("ix_api_rate_limit_counters_expires_at", "expires_at"),
    )


class AiDailyUsage(Base):
    """Persistent daily global Gemini request and token usage ledger."""

    __tablename__ = "ai_daily_usage"

    usage_date: Mapped[date] = mapped_column(Date, primary_key=True)
    request_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )

    __table_args__ = (
        CheckConstraint("request_count >= 0", name="ck_ai_daily_usage_request_count_nonneg"),
        CheckConstraint("input_tokens >= 0", name="ck_ai_daily_usage_input_tokens_nonneg"),
        CheckConstraint("output_tokens >= 0", name="ck_ai_daily_usage_output_tokens_nonneg"),
    )


class AiTailorCache(Base):
    """Short-lived cache of validated tailored resume payloads keyed by SHA-256 digest."""

    __tablename__ = "ai_tailor_cache"

    cache_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    payload_json: Mapped[dict] = mapped_column(
        JSON().with_variant(JSONB, "postgresql"),
        nullable=False,
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    __table_args__ = (
        CheckConstraint("length(cache_key) = 64", name="ck_ai_tailor_cache_key_len"),
        Index("ix_ai_tailor_cache_expires_at", "expires_at"),
    )
