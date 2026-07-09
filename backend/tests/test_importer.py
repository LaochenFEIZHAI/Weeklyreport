import pytest

from app.constants import Category, RowStatus
from app.services.classifier import ClassificationResult
from app.services.importer import ImportValidationError, parse_import_file


class LowConfidenceClassifier:
    async def classify(self, *, desc: str, dept: str, area: str) -> ClassificationResult:
        return ClassificationResult(Category.SOFTWARE, 0.5, "需要人工确认")


@pytest.mark.asyncio
async def test_parse_import_file_marks_low_confidence_for_review() -> None:
    content = "日期,科室,问题描述,区域\n2026-06-29,骨一科,软件打不开,\n".encode()

    parsed = await parse_import_file(
        filename="weekly.csv",
        content=content,
        classifier=LowConfidenceClassifier(),
    )

    assert parsed.week_key == "2026-W27"
    assert parsed.error_count == 1
    assert parsed.rows[0].validation_status == RowStatus.NEEDS_REVIEW
    assert parsed.rows[0].final_category == Category.SOFTWARE


@pytest.mark.asyncio
async def test_parse_import_file_rejects_mixed_weeks() -> None:
    content = (
        "日期,科室,问题描述\n"
        "2026-06-29,骨一科,打印不了\n"
        "2026-07-06,门诊,电脑坏了\n"
    ).encode()

    with pytest.raises(
        ImportValidationError,
        match="单个文件必须只包含一个 ISO 周次的数据",
    ):
        await parse_import_file(
            filename="weekly.csv",
            content=content,
            classifier=LowConfidenceClassifier(),
        )
