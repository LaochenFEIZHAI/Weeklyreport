import csv
import hashlib
from dataclasses import dataclass
from datetime import date
from io import BytesIO, StringIO
from pathlib import Path
from typing import Protocol

from openpyxl import Workbook, load_workbook

from app.constants import AREA_EMPTY, Category, RowStatus
from app.services.classifier import ClassificationResult, LLMClassifier
from app.services.week import week_key_from_date


REQUIRED_COLUMNS = ("日期", "科室", "问题描述")
OPTIONAL_COLUMNS = ("区域",)
ALL_COLUMNS = (*REQUIRED_COLUMNS, *OPTIONAL_COLUMNS)


class Classifier(Protocol):
    async def classify(self, *, desc: str, dept: str, area: str) -> ClassificationResult: ...


@dataclass(frozen=True)
class ParsedImportRow:
    source_row_no: int
    ticket_date: date | None
    week_key: str | None
    dept: str
    area: str
    desc: str
    model_category: Category | None
    model_confidence: float | None
    model_reason: str | None
    final_category: Category | None
    validation_status: RowStatus
    validation_errors: list[str]


@dataclass(frozen=True)
class ParsedImport:
    filename: str
    file_sha256: str
    week_key: str
    rows: list[ParsedImportRow]

    @property
    def error_count(self) -> int:
        return sum(row.validation_status != RowStatus.VALID for row in self.rows)


class ImportValidationError(ValueError):
    pass


def file_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def normalize_area(value: str | None) -> str:
    stripped = (value or "").strip()
    return stripped or AREA_EMPTY


def parse_date(value: object) -> date | None:
    if isinstance(value, date):
        return value
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _read_csv(content: bytes) -> list[dict[str, object]]:
    text = content.decode("utf-8-sig")
    reader = csv.DictReader(StringIO(text))
    if not reader.fieldnames:
        raise ImportValidationError("CSV 文件缺少表头")
    return [dict(row) for row in reader]


def _read_xlsx(content: bytes) -> list[dict[str, object]]:
    workbook = load_workbook(BytesIO(content), data_only=True)
    sheet = workbook.active
    rows = list(sheet.iter_rows(values_only=True))
    if not rows:
        raise ImportValidationError("Excel 文件为空")
    headers = [str(cell).strip() if cell is not None else "" for cell in rows[0]]
    return [dict(zip(headers, row, strict=False)) for row in rows[1:] if any(cell is not None for cell in row)]


def read_rows(filename: str, content: bytes) -> list[dict[str, object]]:
    suffix = Path(filename).suffix.lower()
    if suffix == ".csv":
        rows = _read_csv(content)
    elif suffix in {".xlsx", ".xlsm"}:
        rows = _read_xlsx(content)
    else:
        raise ImportValidationError("仅支持 .xlsx、.xlsm、.csv 文件")

    if not rows:
        raise ImportValidationError("文件没有可导入的数据行")
    headers = set(rows[0].keys())
    missing = [column for column in REQUIRED_COLUMNS if column not in headers]
    if missing:
        raise ImportValidationError(f"缺少必填列：{', '.join(missing)}")
    return rows


async def parse_import_file(
    *, filename: str, content: bytes, classifier: Classifier | None = None
) -> ParsedImport:
    classifier = classifier or LLMClassifier()
    raw_rows = read_rows(filename, content)
    parsed_rows: list[ParsedImportRow] = []
    week_keys: set[str] = set()

    for idx, raw in enumerate(raw_rows, start=2):
        errors: list[str] = []
        ticket_date = parse_date(raw.get("日期"))
        dept = str(raw.get("科室") or "").strip()
        desc = str(raw.get("问题描述") or "").strip()
        area = normalize_area(str(raw.get("区域") or ""))
        week_key = week_key_from_date(ticket_date) if ticket_date else None
        if week_key:
            week_keys.add(week_key)

        if ticket_date is None:
            errors.append("日期必须为 YYYY-MM-DD")
        if not dept:
            errors.append("科室不能为空")
        if not desc:
            errors.append("问题描述不能为空")

        classification = None
        if not errors:
            classification = await classifier.classify(desc=desc, dept=dept, area=area)
            if not classification.is_confident:
                errors.append("分类置信度不足，需要人工确认")

        status = RowStatus.INVALID if any(error != "分类置信度不足，需要人工确认" for error in errors) else RowStatus.NEEDS_REVIEW
        final_category = None
        if classification and classification.is_confident:
            status = RowStatus.VALID
            final_category = classification.category
        elif classification and classification.category:
            final_category = classification.category

        parsed_rows.append(
            ParsedImportRow(
                source_row_no=idx,
                ticket_date=ticket_date,
                week_key=week_key,
                dept=dept,
                area=area,
                desc=desc,
                model_category=classification.category if classification else None,
                model_confidence=classification.confidence if classification else None,
                model_reason=classification.reason if classification else None,
                final_category=final_category,
                validation_status=status,
                validation_errors=errors,
            )
        )

    if len(week_keys) != 1:
        raise ImportValidationError("单个文件必须只包含一个 ISO 周次的数据")
    return ParsedImport(filename, file_sha256(content), next(iter(week_keys)), parsed_rows)


def make_template_csv() -> bytes:
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(ALL_COLUMNS)
    writer.writerow(["2026-06-29", "骨一科", "", "共享打印机打印不了，删除驱动重新配置共享"])
    return output.getvalue().encode("utf-8-sig")


def make_template_xlsx() -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "周报导入模板"
    sheet.append(list(ALL_COLUMNS))
    sheet.append(["2026-06-29", "骨一科", "", "共享打印机打印不了，删除驱动重新配置共享"])
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()

