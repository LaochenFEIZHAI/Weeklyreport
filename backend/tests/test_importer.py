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


@pytest.mark.asyncio
async def test_parse_plain_text_weekly_report() -> None:
    content = (
        "6.22 内二科电脑没网络，5口交换机坏，换新的。 "
        "大厅LED屏画面显示不正常，重启电源开关正常。 "
        "体检中心卡片打印机打印不出，软件问题，升级软件即可。 "
        "6.23 献血屋电脑没外网，排查后确认外网链路有问题。 "
        "骨二科电脑能启动，画面不显示，清洁内存解决。"
    ).encode()

    parsed = await parse_import_file(
        filename="weekly-2026.txt",
        content=content,
        classifier=LowConfidenceClassifier(),
    )

    assert parsed.week_key == "2026-W26"
    assert len(parsed.rows) == 5
    assert [row.dept for row in parsed.rows] == ["内二科", "大厅", "体检中心", "献血屋", "骨二科"]
    assert parsed.rows[0].ticket_date.isoformat() == "2026-06-22"
    assert parsed.rows[-1].ticket_date.isoformat() == "2026-06-23"
    assert parsed.rows[2].desc.startswith("体检中心卡片打印机打印不出")


@pytest.mark.asyncio
async def test_parse_plain_text_weekly_report_keeps_numbered_steps_together() -> None:
    content = (
        "6.25 4楼保密室国产电脑异常断电后进不去系统，问题：一直在左上角显示光标。 "
        "解决方法： 1、拆下硬盘后开机排查主板。 "
        "2、使用命令确认硬盘及分区显示正常。 "
        "3、修复系统引导后重启，即可正常进入桌面。 "
        "骨二科俩台电脑没有黑体字，从有黑体字的电脑复制字体文件安装即可。"
    ).encode()

    parsed = await parse_import_file(
        filename="weekly-2026.txt",
        content=content,
        classifier=LowConfidenceClassifier(),
    )

    assert parsed.week_key == "2026-W26"
    assert len(parsed.rows) == 2
    assert parsed.rows[0].dept == "4楼保密室"
    assert "2、使用命令确认硬盘及分区显示正常" in parsed.rows[0].desc
    assert "3、修复系统引导后重启" in parsed.rows[0].desc
    assert parsed.rows[1].dept == "骨二科"
