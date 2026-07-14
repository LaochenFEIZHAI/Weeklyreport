# ruff: noqa: E501

"""initial schema

Revision ID: 20260708_0001
Revises:
Create Date: 2026-07-08 00:00:00
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "20260708_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


category_enum = sa.Enum(
    "打印机故障与维护",
    "电脑硬件维修",
    "网络故障",
    "软件与系统故障",
    "设备调配与厂商质保",
    name="category",
    native_enum=False,
)
role_enum = sa.Enum("admin", "editor", "viewer", name="role", native_enum=False)
import_status_enum = sa.Enum("draft", "published", "failed", name="importstatus", native_enum=False)
row_status_enum = sa.Enum("valid", "needs_review", "invalid", name="rowstatus", native_enum=False)
week_version_status_enum = sa.Enum("active", "archived", name="weekversionstatus", native_enum=False)
json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("username", sa.String(length=80), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", role_enum, nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_users_username", "users", ["username"], unique=True)

    op.create_table(
        "import_batches",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("file_sha256", sa.String(length=64), nullable=False),
        sa.Column("status", import_status_enum, nullable=False),
        sa.Column("week_key", sa.String(length=10), nullable=True),
        sa.Column("total_rows", sa.Integer(), nullable=False),
        sa.Column("error_count", sa.Integer(), nullable=False),
        sa.Column("uploaded_by_id", sa.Integer(), nullable=True),
        sa.Column("published_by_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["published_by_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["uploaded_by_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_import_batches_file_sha256", "import_batches", ["file_sha256"], unique=False)
    op.create_index("ix_import_batches_week_key", "import_batches", ["week_key"], unique=False)

    op.create_table(
        "import_rows",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=False),
        sa.Column("source_row_no", sa.Integer(), nullable=False),
        sa.Column("ticket_date", sa.Date(), nullable=True),
        sa.Column("week_key", sa.String(length=10), nullable=True),
        sa.Column("dept", sa.String(length=120), nullable=False),
        sa.Column("area", sa.String(length=120), nullable=False),
        sa.Column("desc", sa.Text(), nullable=False),
        sa.Column("model_category", category_enum, nullable=True),
        sa.Column("model_confidence", sa.Float(), nullable=True),
        sa.Column("model_reason", sa.Text(), nullable=True),
        sa.Column("final_category", category_enum, nullable=True),
        sa.Column("validation_status", row_status_enum, nullable=False),
        sa.Column("validation_errors", json_type, nullable=True),
        sa.ForeignKeyConstraint(["batch_id"], ["import_batches.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_import_rows_batch_id", "import_rows", ["batch_id"], unique=False)
    op.create_index("ix_import_rows_batch_row", "import_rows", ["batch_id", "source_row_no"], unique=True)
    op.create_index("ix_import_rows_week_key", "import_rows", ["week_key"], unique=False)

    op.create_table(
        "week_versions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("week_key", sa.String(length=10), nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("status", week_version_status_enum, nullable=False),
        sa.Column("batch_id", sa.Integer(), nullable=True),
        sa.Column("ticket_count", sa.Integer(), nullable=False),
        sa.Column("published_by_id", sa.Integer(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["batch_id"], ["import_batches.id"]),
        sa.ForeignKeyConstraint(["published_by_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_week_versions_batch_id", "week_versions", ["batch_id"], unique=False)
    op.create_index("ix_week_versions_week_key", "week_versions", ["week_key"], unique=False)
    op.create_index("ix_week_versions_week_version", "week_versions", ["week_key", "version_no"], unique=True)

    op.create_table(
        "tickets",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("week_version_id", sa.Integer(), nullable=False),
        sa.Column("source_row_no", sa.Integer(), nullable=True),
        sa.Column("ticket_date", sa.Date(), nullable=False),
        sa.Column("date_label", sa.String(length=8), nullable=False),
        sa.Column("dept", sa.String(length=120), nullable=False),
        sa.Column("area", sa.String(length=120), nullable=False),
        sa.Column("category", category_enum, nullable=False),
        sa.Column("desc", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(["week_version_id"], ["week_versions.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_tickets_category", "tickets", ["category"], unique=False)
    op.create_index("ix_tickets_dept", "tickets", ["dept"], unique=False)
    op.create_index("ix_tickets_ticket_date", "tickets", ["ticket_date"], unique=False)
    op.create_index("ix_tickets_week_version_id", "tickets", ["week_version_id"], unique=False)

    op.create_table(
        "dashboard_snapshots",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("week_key", sa.String(length=10), nullable=False),
        sa.Column("week_version_id", sa.Integer(), nullable=False),
        sa.Column("payload_json", json_type, nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["week_version_id"], ["week_versions.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("week_version_id"),
    )
    op.create_index("ix_dashboard_snapshots_week_key", "dashboard_snapshots", ["week_key"], unique=False)

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("actor_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("entity_type", sa.String(length=80), nullable=False),
        sa.Column("entity_id", sa.String(length=80), nullable=True),
        sa.Column("metadata_json", json_type, nullable=True),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"], unique=False)
    op.create_index("ix_audit_logs_actor_id", "audit_logs", ["actor_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_audit_logs_actor_id", table_name="audit_logs")
    op.drop_index("ix_audit_logs_action", table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_index("ix_dashboard_snapshots_week_key", table_name="dashboard_snapshots")
    op.drop_table("dashboard_snapshots")
    op.drop_index("ix_tickets_week_version_id", table_name="tickets")
    op.drop_index("ix_tickets_ticket_date", table_name="tickets")
    op.drop_index("ix_tickets_dept", table_name="tickets")
    op.drop_index("ix_tickets_category", table_name="tickets")
    op.drop_table("tickets")
    op.drop_index("ix_week_versions_week_version", table_name="week_versions")
    op.drop_index("ix_week_versions_week_key", table_name="week_versions")
    op.drop_index("ix_week_versions_batch_id", table_name="week_versions")
    op.drop_table("week_versions")
    op.drop_index("ix_import_rows_week_key", table_name="import_rows")
    op.drop_index("ix_import_rows_batch_row", table_name="import_rows")
    op.drop_index("ix_import_rows_batch_id", table_name="import_rows")
    op.drop_table("import_rows")
    op.drop_index("ix_import_batches_week_key", table_name="import_batches")
    op.drop_index("ix_import_batches_file_sha256", table_name="import_batches")
    op.drop_table("import_batches")
    op.drop_index("ix_users_username", table_name="users")
    op.drop_table("users")
