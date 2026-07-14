import csv
import hashlib
import re
from dataclasses import dataclass
from datetime import date
from io import BytesIO, StringIO
from pathlib import Path
from collections.abc import Callable
from typing import Protocol

from openpyxl import Workbook, load_workbook

from app.constants import AREA_EMPTY, Category, DepartmentSource, RowStatus
from app.services.classifier import ClassificationResult, LLMClassifier
from app.services.departments import DepartmentResolver
from app.services.week import week_key_from_date


REQUIRED_COLUMNS = ("日期", "科室", "问题描述")
OPTIONAL_COLUMNS = ("区域",)
ALL_COLUMNS = (*REQUIRED_COLUMNS, *OPTIONAL_COLUMNS)
TEXT_REPORT_SUFFIXES = {".txt", ".md"}
RAW_REPORT_DEPT_UNKNOWN = "未标明科室"
YEAR_RE = re.compile(r"(?<!\d)(20\d{2})(?!\d)")
DATE_MARKER_RE = re.compile(
    r"(?<![A-Za-z0-9])"
    r"(?P<month>0?[1-9]|1[0-2])"
    r"(?:[./]|月)"
    r"(?P<day>0?[1-9]|[12]\d|3[01])"
    r"日?"
    r"(?=\s|$)"
)
DEVICE_CUE_PATTERN = (
    r"(?:国产)?电脑|(?:卡片|激光|华为|惠普|奔图|HP1020|hp1020)?打印机|"
    r"条形机|条码机|标签机|(?:国产)?一体机|LED屏|飞秋软件|"
    r"内网|外网|共享|不通电|没网络|没有黑体字|不能双面打印|卡纸|花屏|报废"
)
DEVICE_CUE_RE = re.compile(DEVICE_CUE_PATTERN)
EMBEDDED_ENTRY_START_RE = re.compile(
    r"\s+"
    r"(?=(?:[A-Za-z0-9一-龥]{1,30})"
    rf"(?:{DEVICE_CUE_PATTERN}))"
)
CONTINUATION_RE = re.compile(r"^(?:\d+[、.．]|解决方法[:：]|处理方法[:：]|问题[:：]|原因[:：])")
TRAILING_DEVICE_COUNT_RE = re.compile(
    r"(?:[0-9一二三四五六七八九十两俩几]+台|一部|两部|俩部|几部)$"
)
ACTION_PREFIXES = (
    "修理",
    "维修",
    "更换",
    "安装",
    "升级",
    "重启",
    "清洁",
    "擦拭",
    "取出",
    "拔出",
    "拿回",
    "加多",
    "加装",
    "测试",
    "排查",
)


class Classifier(Protocol):
    async def classify(self, *, desc: str, dept: str, area: str) -> ClassificationResult: ...


ImportProgressCallback = Callable[[str, int, int], None]


@dataclass(frozen=True)
class ParsedImportRow:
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


def _decode_text(content: bytes) -> str:
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="replace")


def _read_csv(content: bytes) -> list[dict[str, object]]:
    text = _decode_text(content)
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


def _xlsx_to_text(content: bytes) -> str:
    workbook = load_workbook(BytesIO(content), data_only=True)
    sheet = workbook.active
    lines: list[str] = []
    for row in sheet.iter_rows(values_only=True):
        values = [str(cell).strip() for cell in row if cell is not None and str(cell).strip()]
        if values:
            lines.append(" ".join(values))
    return "\n".join(lines)


def _infer_report_year(filename: str, text: str) -> int:
    filename_match = YEAR_RE.search(Path(filename).stem)
    if filename_match:
        return int(filename_match.group(1))
    text_match = YEAR_RE.search(text)
    if text_match:
        return int(text_match.group(1))
    return date.today().year


def _normalize_report_text(text: str) -> str:
    normalized = text.replace("\u3000", " ")
    normalized = normalized.replace("\r\n", "\n").replace("\r", "\n")
    normalized = re.sub(r"[ \t]+", " ", normalized)
    normalized = re.sub(r"\n+", "\n", normalized)
    return normalized.strip()


def _split_date_blocks(text: str, year: int) -> list[tuple[int, date, str]]:
    matches = list(DATE_MARKER_RE.finditer(text))
    blocks: list[tuple[int, date, str]] = []
    for index, match in enumerate(matches):
        month = int(match.group("month"))
        day = int(match.group("day"))
        try:
            ticket_date = date(year, month, day)
        except ValueError:
            continue
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        block = text[start:end].strip()
        if block:
            blocks.append((index + 1, ticket_date, block))
    return blocks


def _rough_ticket_fragments(block: str) -> list[str]:
    one_line = re.sub(r"\s+", " ", block).strip()
    if not one_line:
        return []
    return [
        match.group(0).strip()
        for match in re.finditer(r"[^。！？!?]+[。！？!?]?", one_line)
        if match.group(0).strip()
    ]


def _split_embedded_entries(text: str) -> list[str]:
    parts = [part.strip() for part in EMBEDDED_ENTRY_START_RE.split(text) if part.strip()]
    return parts or [text.strip()]


def _split_ticket_texts(block: str) -> list[str]:
    tickets: list[str] = []
    for fragment in _rough_ticket_fragments(block):
        for part in _split_embedded_entries(fragment):
            if not part:
                continue
            if tickets and CONTINUATION_RE.match(part):
                tickets[-1] = f"{tickets[-1]} {part}"
            else:
                tickets.append(part)
    return tickets


def _looks_like_action_prefix(prefix: str) -> bool:
    return prefix.startswith(ACTION_PREFIXES)


def _extract_dept(text: str) -> str:
    cleaned = text.strip(" ，,。；;")
    match = DEVICE_CUE_RE.search(cleaned)
    if not match:
        return RAW_REPORT_DEPT_UNKNOWN
    prefix = cleaned[: match.start()].strip(" ，,。；;")
    prefix = TRAILING_DEVICE_COUNT_RE.sub("", prefix).strip(" ，,。；;")
    if not prefix or _looks_like_action_prefix(prefix):
        return RAW_REPORT_DEPT_UNKNOWN
    return prefix[:40]


def _read_text_report(filename: str, text: str) -> list[dict[str, object]]:
    normalized = _normalize_report_text(text)
    if not normalized:
        raise ImportValidationError("周报文本为空")
    year = _infer_report_year(filename, normalized)
    blocks = _split_date_blocks(normalized, year)
    if not blocks:
        raise ImportValidationError("未识别到形如 6.22 的日期段")

    rows: list[dict[str, object]] = []
    for block_index, ticket_date, block in blocks:
        for ticket_text in _split_ticket_texts(block):
            rows.append(
                {
                    "日期": ticket_date,
                    "科室": _extract_dept(ticket_text),
                    "区域": AREA_EMPTY,
                    "问题描述": ticket_text.strip(),
                    "_source_row_no": block_index,
                    "_unstructured": True,
                }
            )
    if not rows:
        raise ImportValidationError("未从周报文本中识别到工单内容")
    return rows


def _missing_required_columns(rows: list[dict[str, object]]) -> list[str]:
    if not rows:
        return list(REQUIRED_COLUMNS)
    headers = set(rows[0].keys())
    return [column for column in REQUIRED_COLUMNS if column not in headers]


def _fallback_text_rows(
    *,
    filename: str,
    text: str,
    missing: list[str] | None = None,
) -> list[dict[str, object]]:
    try:
        return _read_text_report(filename, text)
    except ImportValidationError as exc:
        if missing:
            raise ImportValidationError(
                f"缺少必填列：{', '.join(missing)}；也未识别到流水周报格式（{exc}）"
            ) from exc
        raise


def read_rows(filename: str, content: bytes) -> list[dict[str, object]]:
    suffix = Path(filename).suffix.lower()
    if suffix in TEXT_REPORT_SUFFIXES:
        rows = _fallback_text_rows(filename=filename, text=_decode_text(content))
    elif suffix == ".csv":
        rows = _read_csv(content)
        missing = _missing_required_columns(rows)
        if missing:
            rows = _fallback_text_rows(
                filename=filename,
                text=_decode_text(content),
                missing=missing,
            )
    elif suffix in {".xlsx", ".xlsm"}:
        rows = _read_xlsx(content)
        missing = _missing_required_columns(rows)
        if missing:
            rows = _fallback_text_rows(
                filename=filename,
                text=_xlsx_to_text(content),
                missing=missing,
            )
    else:
        raise ImportValidationError("仅支持 .xlsx、.xlsm、.csv、.txt、.md 文件")

    if not rows:
        raise ImportValidationError("文件没有可导入的数据行")
    missing = _missing_required_columns(rows)
    if missing:
        raise ImportValidationError(f"缺少必填列：{', '.join(missing)}")
    return rows


async def parse_import_file(
    *,
    filename: str,
    content: bytes,
    classifier: Classifier | None = None,
    department_resolver: DepartmentResolver | None = None,
    progress_callback: ImportProgressCallback | None = None,
) -> ParsedImport:
    classifier = classifier or LLMClassifier()
    raw_rows = read_rows(filename, content)
    parsed_rows: list[ParsedImportRow] = []
    week_keys: set[str] = set()
    total_rows = len(raw_rows)
    if progress_callback:
        progress_callback("parsing", 0, total_rows)

    for position, raw in enumerate(raw_rows, start=1):
        idx = position + 1
        structural_errors: list[str] = []
        review_errors: list[str] = []
        ticket_date = parse_date(raw.get("日期"))
        raw_dept = str(raw.get("科室") or "").strip()
        desc = str(raw.get("问题描述") or "").strip()
        area = normalize_area(str(raw.get("区域") or ""))
        week_key = week_key_from_date(ticket_date) if ticket_date else None
        if week_key:
            week_keys.add(week_key)

        if ticket_date is None:
            structural_errors.append("日期必须为 YYYY-MM-DD")
        if not raw_dept:
            structural_errors.append("科室不能为空")
        if not desc:
            structural_errors.append("问题描述不能为空")

        department_id = None
        dept = raw_dept
        department_source = None
        department_confidence = None
        department_reason = None
        if department_resolver is not None and raw_dept and desc:
            if progress_callback:
                progress_callback("resolving", position, total_rows)
            resolution = await department_resolver.resolve(
                raw_dept=raw_dept,
                desc=desc,
                area=area,
                is_unstructured=bool(raw.get("_unstructured")),
            )
            department_id = resolution.department_id
            dept = resolution.dept
            area = resolution.area
            department_source = resolution.source
            department_confidence = resolution.confidence
            department_reason = resolution.reason
            if resolution.needs_review:
                review_errors.append("科室识别需要人工确认")

        classification = None
        if not structural_errors:
            if progress_callback:
                progress_callback("classifying", position, total_rows)
            classification = await classifier.classify(desc=desc, dept=dept, area=area)
            if not classification.is_confident:
                review_errors.append("分类置信度不足，需要人工确认")

        status = RowStatus.INVALID if structural_errors else RowStatus.NEEDS_REVIEW
        final_category = None
        if classification and classification.is_confident:
            final_category = classification.category
        elif classification and classification.category:
            final_category = classification.category
        if not structural_errors and not review_errors:
            status = RowStatus.VALID

        parsed_rows.append(
            ParsedImportRow(
                source_row_no=idx,
                ticket_date=ticket_date,
                week_key=week_key,
                department_id=department_id,
                dept=dept,
                area=area,
                desc=desc,
                department_source=department_source,
                department_confidence=department_confidence,
                department_reason=department_reason,
                model_category=classification.category if classification else None,
                model_confidence=classification.confidence if classification else None,
                model_reason=classification.reason if classification else None,
                final_category=final_category,
                validation_status=status,
                validation_errors=[*structural_errors, *review_errors],
            )
        )
        if progress_callback:
            progress_callback("processed", position, total_rows)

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
