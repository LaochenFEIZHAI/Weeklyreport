from enum import StrEnum


class Category(StrEnum):
    PRINTER = "打印机故障与维护"
    HARDWARE = "电脑硬件维修"
    NETWORK = "网络故障"
    SOFTWARE = "软件与系统故障"
    DEVICE = "设备调配与厂商质保"


CATEGORIES: tuple[Category, ...] = (
    Category.PRINTER,
    Category.HARDWARE,
    Category.NETWORK,
    Category.SOFTWARE,
    Category.DEVICE,
)


class Role(StrEnum):
    ADMIN = "admin"
    EDITOR = "editor"
    VIEWER = "viewer"


class ImportStatus(StrEnum):
    DRAFT = "draft"
    PUBLISHED = "published"
    FAILED = "failed"


class UploadStatus(StrEnum):
    UPLOADING = "uploading"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class RowStatus(StrEnum):
    VALID = "valid"
    NEEDS_REVIEW = "needs_review"
    INVALID = "invalid"


class DepartmentSource(StrEnum):
    ALIAS = "alias"
    LLM = "llm"
    MANUAL = "manual"
    FALLBACK = "fallback"


class WeekVersionStatus(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"


AREA_EMPTY = "—"
