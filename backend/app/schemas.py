from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field

from app.constants import Category, DepartmentSource, ImportStatus, Role, RowStatus, WeekVersionStatus


class LoginRequest(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    id: int
    username: str
    role: Role
    is_active: bool

    model_config = {"from_attributes": True}


class UserCreate(BaseModel):
    username: str = Field(min_length=2, max_length=80)
    password: str = Field(min_length=8, max_length=128)
    role: Role = Role.VIEWER
    is_active: bool = True


class UserPatch(BaseModel):
    password: str | None = Field(default=None, min_length=8, max_length=128)
    role: Role | None = None
    is_active: bool | None = None


class DepartmentAliasInput(BaseModel):
    alias: str = Field(min_length=1, max_length=120)
    area_hint: str | None = Field(default=None, max_length=120)


class DepartmentAliasOut(BaseModel):
    id: int
    alias: str
    area_hint: str | None

    model_config = {"from_attributes": True}


class DepartmentCreate(BaseModel):
    canonical_name: str = Field(min_length=1, max_length=120)
    is_active: bool = True
    is_fallback: bool = False
    aliases: list[DepartmentAliasInput] = Field(default_factory=list)


class DepartmentPatch(BaseModel):
    canonical_name: str | None = Field(default=None, min_length=1, max_length=120)
    is_active: bool | None = None
    is_fallback: bool | None = None
    aliases: list[DepartmentAliasInput] | None = None


class DepartmentOut(BaseModel):
    id: int
    canonical_name: str
    is_active: bool
    is_fallback: bool
    aliases: list[DepartmentAliasOut] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class ImportRowOut(BaseModel):
    id: int
    source_row_no: int
    ticket_date: date | None
    week_key: str | None
    department_id: int | None
    dept: str
    area: str
    desc: str
    department_source: DepartmentSource | None
    department_confidence: float | None
    department_reason: str | None
    model_category: Category | None
    model_confidence: float | None
    model_reason: str | None
    final_category: Category | None
    validation_status: RowStatus
    validation_errors: list[str]

    model_config = {"from_attributes": True}


class ImportBatchOut(BaseModel):
    id: int
    filename: str
    file_sha256: str
    status: ImportStatus
    week_key: str | None
    total_rows: int
    error_count: int
    created_at: datetime
    published_at: datetime | None
    rows: list[ImportRowOut] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class ImportUploadCreate(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    file_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    total_size: int = Field(ge=1)


class ImportUploadSessionOut(BaseModel):
    id: int
    filename: str
    file_sha256: str
    total_size: int
    uploaded_size: int
    chunk_size: int
    status: str
    resumed: bool
    batch_id: int | None


class ImportUploadChunkOut(BaseModel):
    id: int
    uploaded_size: int
    total_size: int
    complete: bool


class ImportRowPatch(BaseModel):
    id: int
    ticket_date: date | None = None
    department_id: int | None = None
    dept: str | None = None
    area: str | None = None
    desc: str | None = None
    final_category: Category | None = None


class ImportRowsPatchRequest(BaseModel):
    rows: list[ImportRowPatch]


class WeekVersionOut(BaseModel):
    id: int
    week_key: str
    version_no: int
    status: WeekVersionStatus
    batch_id: int | None
    ticket_count: int
    published_at: datetime
    archived_at: datetime | None

    model_config = {"from_attributes": True}


class AuditLogOut(BaseModel):
    id: int
    actor_id: int | None
    action: str
    entity_type: str
    entity_id: str | None
    metadata_json: dict[str, Any]
    ip_address: str | None
    user_agent: str | None
    created_at: datetime

    model_config = {"from_attributes": True}
