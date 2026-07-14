from datetime import date, datetime
from typing import Any

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy import Enum as SAEnum
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.constants import (
    Category,
    DepartmentSource,
    ImportStatus,
    Role,
    RowStatus,
    UploadStatus,
    WeekVersionStatus,
)
from app.db.base import Base


def enum_column(enum_cls: type, **kwargs: Any) -> Mapped[str]:
    return mapped_column(
        SAEnum(
            enum_cls,
            native_enum=False,
            validate_strings=True,
            values_callable=lambda members: [member.value for member in members],
        ),
        **kwargs,
    )


def json_column(default: Any | None = None) -> Mapped[Any]:
    return mapped_column(JSON().with_variant(JSONB, "postgresql"), default=default)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[Role] = enum_column(Role, default=Role.VIEWER, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Department(Base):
    __tablename__ = "departments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    canonical_name: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_fallback: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    aliases: Mapped[list["DepartmentAlias"]] = relationship(
        back_populates="department", cascade="all, delete-orphan", order_by="DepartmentAlias.alias"
    )
    import_rows: Mapped[list["ImportRow"]] = relationship(back_populates="department")
    tickets: Mapped[list["Ticket"]] = relationship(back_populates="department")


class DepartmentAlias(Base):
    __tablename__ = "department_aliases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    department_id: Mapped[int] = mapped_column(
        ForeignKey("departments.id", ondelete="CASCADE"), index=True
    )
    alias: Mapped[str] = mapped_column(String(120))
    normalized_alias: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    area_hint: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    department: Mapped[Department] = relationship(back_populates="aliases")


class ImportBatch(Base):
    __tablename__ = "import_batches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    filename: Mapped[str] = mapped_column(String(255))
    file_sha256: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[ImportStatus] = enum_column(ImportStatus, default=ImportStatus.DRAFT, nullable=False)
    week_key: Mapped[str | None] = mapped_column(String(10), index=True)
    total_rows: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    uploaded_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    published_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    rows: Mapped[list["ImportRow"]] = relationship(
        back_populates="batch", cascade="all, delete-orphan", order_by="ImportRow.source_row_no"
    )


class ImportUploadSession(Base):
    __tablename__ = "import_upload_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    filename: Mapped[str] = mapped_column(String(255))
    file_sha256: Mapped[str] = mapped_column(String(64), index=True)
    total_size: Mapped[int] = mapped_column(Integer)
    uploaded_size: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[UploadStatus] = enum_column(
        UploadStatus, default=UploadStatus.UPLOADING, nullable=False
    )
    uploaded_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    batch_id: Mapped[int | None] = mapped_column(
        ForeignKey("import_batches.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ImportRow(Base):
    __tablename__ = "import_rows"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    batch_id: Mapped[int] = mapped_column(ForeignKey("import_batches.id", ondelete="CASCADE"), index=True)
    source_row_no: Mapped[int] = mapped_column(Integer)
    ticket_date: Mapped[date | None] = mapped_column(Date)
    week_key: Mapped[str | None] = mapped_column(String(10), index=True)
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"), index=True)
    dept: Mapped[str] = mapped_column(String(120), default="")
    area: Mapped[str] = mapped_column(String(120), default="—")
    desc: Mapped[str] = mapped_column(Text, default="")
    department_source: Mapped[DepartmentSource | None] = enum_column(
        DepartmentSource, nullable=True
    )
    department_confidence: Mapped[float | None] = mapped_column(Float)
    department_reason: Mapped[str | None] = mapped_column(Text)
    model_category: Mapped[Category | None] = enum_column(Category, nullable=True)
    model_confidence: Mapped[float | None] = mapped_column(Float)
    model_reason: Mapped[str | None] = mapped_column(Text)
    final_category: Mapped[Category | None] = enum_column(Category, nullable=True)
    validation_status: Mapped[RowStatus] = enum_column(
        RowStatus, default=RowStatus.NEEDS_REVIEW, nullable=False
    )
    validation_errors: Mapped[Any] = json_column(default=list)

    batch: Mapped[ImportBatch] = relationship(back_populates="rows")
    department: Mapped[Department | None] = relationship(back_populates="import_rows")


class WeekVersion(Base):
    __tablename__ = "week_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    week_key: Mapped[str] = mapped_column(String(10), index=True)
    version_no: Mapped[int] = mapped_column(Integer)
    status: Mapped[WeekVersionStatus] = enum_column(
        WeekVersionStatus, default=WeekVersionStatus.ACTIVE, nullable=False
    )
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("import_batches.id"), index=True)
    ticket_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    published_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    tickets: Mapped[list["Ticket"]] = relationship(back_populates="week_version")


class Ticket(Base):
    __tablename__ = "tickets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    week_version_id: Mapped[int] = mapped_column(ForeignKey("week_versions.id"), index=True)
    source_row_no: Mapped[int | None] = mapped_column(Integer)
    ticket_date: Mapped[date] = mapped_column(Date, index=True)
    date_label: Mapped[str] = mapped_column(String(8))
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"), index=True)
    dept: Mapped[str] = mapped_column(String(120), index=True)
    area: Mapped[str] = mapped_column(String(120), default="—")
    category: Mapped[Category] = enum_column(Category, nullable=False, index=True)
    desc: Mapped[str] = mapped_column(Text)

    week_version: Mapped[WeekVersion] = relationship(back_populates="tickets")
    department: Mapped[Department | None] = relationship(back_populates="tickets")


class DashboardSnapshot(Base):
    __tablename__ = "dashboard_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    week_key: Mapped[str] = mapped_column(String(10), index=True)
    week_version_id: Mapped[int] = mapped_column(ForeignKey("week_versions.id"), unique=True)
    payload_json: Mapped[Any] = json_column(default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    action: Mapped[str] = mapped_column(String(80), index=True)
    entity_type: Mapped[str] = mapped_column(String(80))
    entity_id: Mapped[str | None] = mapped_column(String(80))
    metadata_json: Mapped[Any] = json_column(default=dict)
    ip_address: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


Index("ix_week_versions_week_version", WeekVersion.week_key, WeekVersion.version_no, unique=True)
Index("ix_import_rows_batch_row", ImportRow.batch_id, ImportRow.source_row_no, unique=True)
Index(
    "ix_import_upload_sessions_resume",
    ImportUploadSession.uploaded_by_id,
    ImportUploadSession.file_sha256,
    ImportUploadSession.total_size,
    ImportUploadSession.status,
)
