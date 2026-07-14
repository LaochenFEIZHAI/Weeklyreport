"""add department index and normalized department links

Revision ID: 20260713_0002
Revises: 20260708_0001
Create Date: 2026-07-13 00:00:00
"""

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.orm import Session


revision: str = "20260713_0002"
down_revision: str | None = "20260708_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


department_source_enum = sa.Enum(
    "alias",
    "llm",
    "manual",
    "fallback",
    name="departmentsource",
    native_enum=False,
)


def upgrade() -> None:
    op.create_table(
        "departments",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("canonical_name", sa.String(length=120), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("is_fallback", sa.Boolean(), nullable=False, server_default=sa.false()),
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
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_departments_canonical_name",
        "departments",
        ["canonical_name"],
        unique=True,
    )

    op.create_table(
        "department_aliases",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("department_id", sa.Integer(), nullable=False),
        sa.Column("alias", sa.String(length=120), nullable=False),
        sa.Column("normalized_alias", sa.String(length=120), nullable=False),
        sa.Column("area_hint", sa.String(length=120), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["department_id"],
            ["departments.id"],
            name="fk_department_aliases_department_id_departments",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_department_aliases_department_id",
        "department_aliases",
        ["department_id"],
        unique=False,
    )
    op.create_index(
        "ix_department_aliases_normalized_alias",
        "department_aliases",
        ["normalized_alias"],
        unique=True,
    )

    with op.batch_alter_table("import_rows") as batch_op:
        batch_op.add_column(sa.Column("department_id", sa.Integer(), nullable=True))
        batch_op.add_column(
            sa.Column("department_source", department_source_enum, nullable=True)
        )
        batch_op.add_column(sa.Column("department_confidence", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("department_reason", sa.Text(), nullable=True))
        batch_op.create_foreign_key(
            "fk_import_rows_department_id_departments",
            "departments",
            ["department_id"],
            ["id"],
        )
        batch_op.create_index(
            "ix_import_rows_department_id", ["department_id"], unique=False
        )

    with op.batch_alter_table("tickets") as batch_op:
        batch_op.add_column(sa.Column("department_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            "fk_tickets_department_id_departments",
            "departments",
            ["department_id"],
            ["id"],
        )
        batch_op.create_index("ix_tickets_department_id", ["department_id"], unique=False)

    if not op.get_context().as_sql:
        # Keep a standalone online upgrade complete: seed the confirmed index
        # and normalize rows that existed before this revision.
        from app.services.departments import backfill_department_links, seed_department_index

        session = Session(bind=op.get_bind())
        try:
            seed_department_index(session)
            backfill_department_links(session)
            session.flush()
        finally:
            session.close()


def downgrade() -> None:
    with op.batch_alter_table("tickets") as batch_op:
        batch_op.drop_index("ix_tickets_department_id")
        batch_op.drop_constraint(
            "fk_tickets_department_id_departments", type_="foreignkey"
        )
        batch_op.drop_column("department_id")

    with op.batch_alter_table("import_rows") as batch_op:
        batch_op.drop_index("ix_import_rows_department_id")
        batch_op.drop_constraint(
            "fk_import_rows_department_id_departments", type_="foreignkey"
        )
        batch_op.drop_column("department_reason")
        batch_op.drop_column("department_confidence")
        batch_op.drop_column("department_source")
        batch_op.drop_column("department_id")

    op.drop_index(
        "ix_department_aliases_normalized_alias", table_name="department_aliases"
    )
    op.drop_index("ix_department_aliases_department_id", table_name="department_aliases")
    op.drop_table("department_aliases")
    op.drop_index("ix_departments_canonical_name", table_name="departments")
    op.drop_table("departments")
