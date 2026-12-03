"""Create persistent resume_documents and resume_versions tables.

Revision ID: 0001_resume_versions
Revises:
Create Date: 2026-12-03
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_resume_versions"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    json_type = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")

    op.create_table(
        "resume_documents",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("stored_filename", sa.String(length=255), nullable=False),
        sa.Column("file_size", sa.Integer(), nullable=False),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False),
        sa.Column("next_version_number", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("file_size >= 0", name="ck_resume_documents_file_size_nonneg"),
        sa.CheckConstraint(
            "next_version_number >= 1", name="ck_resume_documents_next_ver_pos"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_resume_documents_created_at",
        "resume_documents",
        ["created_at"],
        unique=False,
    )

    op.create_table(
        "resume_versions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("resume_document_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("job_title", sa.String(length=200), nullable=True),
        sa.Column("company_name", sa.String(length=200), nullable=True),
        sa.Column("job_description_snapshot", sa.Text(), nullable=True),
        sa.Column("ats_score", sa.Float(), nullable=True),
        sa.Column("tailored_content", json_type, nullable=False),
        sa.Column("review_status", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "version_number >= 1", name="ck_resume_version_positive"
        ),
        sa.CheckConstraint(
            "ats_score IS NULL OR (ats_score >= 0.0 AND ats_score <= 100.0)",
            name="ck_resume_version_ats_score_range",
        ),
        sa.CheckConstraint(
            "review_status IN ('pending_user_review', 'approved_by_user')",
            name="ck_resume_version_review_status",
        ),
        sa.ForeignKeyConstraint(
            ["resume_document_id"],
            ["resume_documents.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "resume_document_id",
            "version_number",
            name="uq_resume_version_number",
        ),
    )
    op.create_index(
        "ix_resume_versions_resume_document_id",
        "resume_versions",
        ["resume_document_id"],
        unique=False,
    )
    op.create_index(
        "ix_resume_versions_doc_created",
        "resume_versions",
        ["resume_document_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_resume_versions_doc_created", table_name="resume_versions")
    op.drop_index(
        "ix_resume_versions_resume_document_id", table_name="resume_versions"
    )
    op.drop_table("resume_versions")
    op.drop_index("ix_resume_documents_created_at", table_name="resume_documents")
    op.drop_table("resume_documents")
