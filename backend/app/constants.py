from enum import StrEnum


class Category(StrEnum):
    PRINTER = "打印机故障与维护"
    HARDWARE = "电脑硬件维修"
    SOFTWARE = "软件与系统故障"
    DEVICE = "设备调配与厂商质保"


CATEGORIES: tuple[Category, ...] = (
    Category.PRINTER,
    Category.HARDWARE,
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


class RowStatus(StrEnum):
    VALID = "valid"
    NEEDS_REVIEW = "needs_review"
    INVALID = "invalid"


class WeekVersionStatus(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"


AREA_EMPTY = "—"

