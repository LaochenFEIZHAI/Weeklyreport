"""add resumable import upload sessions

Revision ID: 20260714_0003
Revises: 20260713_0002
Create Date: 2026-07-14 00:00:00
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "20260714_0003"
down_revision: str | None = "20260713_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


upload_status_enum = sa.Enum(
    "uploading",
    "processing",
    "completed",
    "failed",
    name="uploadstatus",
    native_enum=False,
)


def upgrade() -> None:
    op.create_table(
        "import_upload_sessions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("file_sha256", sa.String(length=64), nullable=False),
        sa.Column("total_size", sa.Integer(), nullable=False),
        sa.Column("uploaded_size", sa.Integer(), server_default="0", nullable=False),
        sa.Column("status", upload_status_enum, server_default="uploading", nullable=False),
        sa.Column("uploaded_by_id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["batch_id"], ["import_batches.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["uploaded_by_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_import_upload_sessions_batch_id",
        "import_upload_sessions",
        ["batch_id"],
        unique=False,
    )
    op.create_index(
        "ix_import_upload_sessions_file_sha256",
        "import_upload_sessions",
        ["file_sha256"],
        unique=False,
    )
    op.create_index(
        "ix_import_upload_sessions_uploaded_by_id",
        "import_upload_sessions",
        ["uploaded_by_id"],
        unique=False,
    )
    op.create_index(
        "ix_import_upload_sessions_resume",
        "import_upload_sessions",
        ["uploaded_by_id", "file_sha256", "total_size", "status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_import_upload_sessions_resume", table_name="import_upload_sessions")
    op.drop_index(
        "ix_import_upload_sessions_uploaded_by_id", table_name="import_upload_sessions"
    )
    op.drop_index(
        "ix_import_upload_sessions_file_sha256", table_name="import_upload_sessions"
    )
    op.drop_index("ix_import_upload_sessions_batch_id", table_name="import_upload_sessions")
    op.drop_table("import_upload_sessions")
