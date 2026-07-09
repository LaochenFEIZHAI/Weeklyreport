from app.constants import Category
from app.services.classifier import ClassificationResult


class AlwaysPrinterClassifier:
    async def classify(self, *, desc: str, dept: str, area: str) -> ClassificationResult:
        return ClassificationResult(Category.PRINTER, 0.98, "测试分类")


def test_import_publish_and_public_dashboard(client, admin_user, monkeypatch) -> None:
    monkeypatch.setattr("app.services.importer.LLMClassifier", AlwaysPrinterClassifier)

    login = client.post(
        "/api/admin/auth/login",
        json={"username": "admin", "password": "change-me-test"},
    )
    assert login.status_code == 200

    content = (
        "\ufeff日期,科室,问题描述,区域\n"
        "2026-06-29,骨一科,共享打印机打印不了,\n"
        "2026-06-30,门诊,默认打印机未配置,分诊处\n"
    )
    uploaded = client.post(
        "/api/admin/imports",
        files={"file": ("weekly.csv", content.encode("utf-8"), "text/csv")},
    )
    assert uploaded.status_code == 200
    batch = uploaded.json()
    assert batch["week_key"] == "2026-W27"
    assert batch["error_count"] == 0
    assert [row["validation_status"] for row in batch["rows"]] == ["valid", "valid"]

    imports = client.get("/api/admin/imports", params={"weekKey": "2026-W27"})
    assert imports.status_code == 200
    assert imports.json()[0]["id"] == batch["id"]

    published = client.post(f"/api/admin/imports/{batch['id']}/publish")
    assert published.status_code == 200
    payload = published.json()["dashboard"]
    assert payload["week"]["total"] == 2
    assert payload["charts"]["categoryPie"][0] == {
        "category": "打印机故障与维护",
        "count": 2,
    }

    dashboard = client.get("/api/public/dashboard", params={"weekKey": "2026-W27"})
    assert dashboard.status_code == 200
    assert dashboard.json()["tickets"][0]["dept"] == "骨一科"

    weeks = client.get("/api/public/weeks")
    assert weeks.status_code == 200
    assert any(week["key"] == "2026-W27" and week["hasData"] for week in weeks.json())
