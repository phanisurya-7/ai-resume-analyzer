"""Create rate limit, daily AI usage, and tailoring cache tables.

Revision ID: 0002_usage_tracking_cache
Revises: 0001_resume_versions
Create Date: 2026-12-04
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0002_usage_tracking_cache"
down_revision: Union[str, Sequence[str], None] = "0001_resume_versions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    json_type = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")

    op.create_table(
        "api_rate_limit_counters",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("scope", sa.String(length=50), nullable=False),
        sa.Column("subject_hash", sa.String(length=64), nullable=False),
        sa.Column("window_key", sa.String(length=64), nullable=False),
        sa.Column("request_count", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("request_count >= 0", name="ck_rate_limit_request_count_nonneg"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "scope",
            "subject_hash",
            "window_key",
            name="uq_rate_limit_scope_subject_window",
        ),
    )
    op.create_index(
        "ix_api_rate_limit_counters_expires_at",
        "api_rate_limit_counters",
        ["expires_at"],
        unique=False,
    )

    op.create_table(
        "ai_daily_usage",
        sa.Column("usage_date", sa.Date(), nullable=False),
        sa.Column("request_count", sa.Integer(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("request_count >= 0", name="ck_ai_daily_usage_request_count_nonneg"),
        sa.CheckConstraint("input_tokens >= 0", name="ck_ai_daily_usage_input_tokens_nonneg"),
        sa.CheckConstraint("output_tokens >= 0", name="ck_ai_daily_usage_output_tokens_nonneg"),
        sa.PrimaryKeyConstraint("usage_date"),
    )

    op.create_table(
        "ai_tailor_cache",
        sa.Column("cache_key", sa.String(length=64), nullable=False),
        sa.Column("payload_json", json_type, nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("length(cache_key) = 64", name="ck_ai_tailor_cache_key_len"),
        sa.PrimaryKeyConstraint("cache_key"),
    )
    op.create_index(
        "ix_ai_tailor_cache_expires_at",
        "ai_tailor_cache",
        ["expires_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_ai_tailor_cache_expires_at", table_name="ai_tailor_cache")
    op.drop_table("ai_tailor_cache")
    op.drop_table("ai_daily_usage")
    op.drop_index("ix_api_rate_limit_counters_expires_at", table_name="api_rate_limit_counters")
    op.drop_table("api_rate_limit_counters")
