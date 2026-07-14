import hashlib
import json

from sqlalchemy import func, select

from app.constants import Category, Role
from app.core.security import hash_password
from app.models import AuditLog, ImportBatch, ImportRow, ImportUploadSession, User
from app.services.classifier import ClassificationResult


class AlwaysPrinterClassifier:
    async def classify(self, *, desc: str, dept: str, area: str) -> ClassificationResult:
        return ClassificationResult(Category.PRINTER, 0.98, "测试分类")


class AlwaysNetworkClassifier:
    async def classify(self, *, desc: str, dept: str, area: str) -> ClassificationResult:
        return ClassificationResult(Category.NETWORK, 0.98, "网络连通性问题")


def test_resumable_import_upload_recovers_offset_and_reuses_completed_batch(
    client, admin_user, db_session, upload_dir, monkeypatch
) -> None:
    monkeypatch.setattr("app.services.importer.LLMClassifier", AlwaysPrinterClassifier)
    assert client.post(
        "/api/admin/auth/login",
        json={"username": "admin", "password": "change-me-test"},
    ).status_code == 200

    content = "日期,科室,问题描述\n2026-06-29,骨一科,打印机故障\n".encode()
    file_sha256 = hashlib.sha256(content).hexdigest()
    create_payload = {
        "filename": "resumable.csv",
        "file_sha256": file_sha256,
        "total_size": len(content),
    }

    created_response = client.post("/api/admin/import-uploads", json=create_payload)
    assert created_response.status_code == 200
    created = created_response.json()
    assert created["uploaded_size"] == 0
    assert created["resumed"] is False

    first_size = len(content) // 2
    first_chunk = client.put(
        f"/api/admin/import-uploads/{created['id']}/chunk",
        content=content[:first_size],
        headers={
            "Content-Type": "application/octet-stream",
            "Upload-Offset": "0",
        },
    )
    assert first_chunk.status_code == 200
    assert first_chunk.json()["uploaded_size"] == first_size

    resumed_response = client.post("/api/admin/import-uploads", json=create_payload)
    assert resumed_response.status_code == 200
    resumed = resumed_response.json()
    assert resumed["id"] == created["id"]
    assert resumed["uploaded_size"] == first_size
    assert resumed["resumed"] is True

    wrong_offset = client.put(
        f"/api/admin/import-uploads/{created['id']}/chunk",
        content=content[first_size:],
        headers={
            "Content-Type": "application/octet-stream",
            "Upload-Offset": "0",
        },
    )
    assert wrong_offset.status_code == 409
    assert wrong_offset.json()["detail"]["expected_offset"] == first_size

    final_chunk = client.put(
        f"/api/admin/import-uploads/{created['id']}/chunk",
        content=content[first_size:],
        headers={
            "Content-Type": "application/octet-stream",
            "Upload-Offset": str(first_size),
        },
    )
    assert final_chunk.status_code == 200
    assert final_chunk.json() == {
        "id": created["id"],
        "uploaded_size": len(content),
        "total_size": len(content),
        "complete": True,
    }

    with client.stream(
        "POST", f"/api/admin/import-uploads/{created['id']}/complete"
    ) as response:
        assert response.status_code == 200
        events = [json.loads(line) for line in response.iter_lines() if line]

    completed = events[-1]
    assert completed["type"] == "complete"
    assert completed["batch"]["filename"] == "resumable.csv"
    assert completed["batch"]["total_rows"] == 1
    assert not (upload_dir / f"{created['id']}.part").exists()

    db_session.expire_all()
    stored_session = db_session.get(ImportUploadSession, created["id"])
    assert stored_session is not None
    assert stored_session.batch_id == completed["batch"]["id"]
    assert stored_session.status.value == "completed"

    reused_response = client.post("/api/admin/import-uploads", json=create_payload)
    assert reused_response.status_code == 200
    reused = reused_response.json()
    assert reused["id"] == created["id"]
    assert reused["status"] == "completed"
    assert reused["batch_id"] == completed["batch"]["id"]
    assert reused["resumed"] is True

    with client.stream(
        "POST", f"/api/admin/import-uploads/{created['id']}/complete"
    ) as response:
        repeated_events = [json.loads(line) for line in response.iter_lines() if line]
    assert repeated_events[-1]["batch"]["id"] == completed["batch"]["id"]


def test_streaming_import_reports_progress_and_returns_batch(client, admin_user, monkeypatch) -> None:
    monkeypatch.setattr("app.services.importer.LLMClassifier", AlwaysPrinterClassifier)
    assert client.post(
        "/api/admin/auth/login",
        json={"username": "admin", "password": "change-me-test"},
    ).status_code == 200

    content = (
        "日期,科室,问题描述,区域\n"
        "2026-06-29,骨一科,共享打印机打印不了,护士站\n"
        "2026-06-30,急诊科,打印机卡纸,主任办公室\n"
    )
    with client.stream(
        "POST",
        "/api/admin/imports/stream",
        files={"file": ("stream-progress.csv", content.encode(), "text/csv")},
    ) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("application/x-ndjson")
        events = [json.loads(line) for line in response.iter_lines() if line]

    progress_events = [event for event in events if event["type"] == "progress"]
    assert progress_events
    assert {event["stage"] for event in progress_events} >= {
        "validating",
        "parsing",
        "classifying",
        "saving",
    }
    percentages = [event["progress"] for event in progress_events]
    assert percentages == sorted(percentages)

    completed = events[-1]
    assert completed["type"] == "complete"
    assert completed["progress"] == 100
    assert completed["batch"]["filename"] == "stream-progress.csv"
    assert completed["batch"]["total_rows"] == 2


def test_draft_import_can_be_deleted_but_published_import_cannot(
    client, admin_user, db_session, monkeypatch
) -> None:
    monkeypatch.setattr("app.services.importer.LLMClassifier", AlwaysPrinterClassifier)
    assert client.post(
        "/api/admin/auth/login",
        json={"username": "admin", "password": "change-me-test"},
    ).status_code == 200

    content = "日期,科室,问题描述\n2026-06-29,骨一科,打印机故障\n".encode()
    draft = client.post(
        "/api/admin/imports",
        files={"file": ("delete-draft.csv", content, "text/csv")},
    ).json()

    viewer = User(
        username="import-viewer",
        password_hash=hash_password("viewer-password"),
        role=Role.VIEWER,
        is_active=True,
    )
    db_session.add(viewer)
    db_session.commit()
    assert client.post("/api/admin/auth/logout").status_code == 200
    assert client.post(
        "/api/admin/auth/login",
        json={"username": "import-viewer", "password": "viewer-password"},
    ).status_code == 200
    assert client.delete(f"/api/admin/imports/{draft['id']}").status_code == 403

    assert client.post("/api/admin/auth/logout").status_code == 200
    assert client.post(
        "/api/admin/auth/login",
        json={"username": "admin", "password": "change-me-test"},
    ).status_code == 200
    deleted = client.delete(f"/api/admin/imports/{draft['id']}")
    assert deleted.status_code == 200
    assert deleted.json() == {"ok": True}
    assert client.get(f"/api/admin/imports/{draft['id']}").status_code == 404

    db_session.expire_all()
    assert db_session.scalar(
        select(func.count()).select_from(ImportRow).where(ImportRow.batch_id == draft["id"])
    ) == 0
    assert db_session.scalar(
        select(func.count()).select_from(ImportBatch).where(ImportBatch.id == draft["id"])
    ) == 0
    audit = db_session.scalar(
        select(AuditLog).where(
            AuditLog.action == "import_deleted",
            AuditLog.entity_id == str(draft["id"]),
        )
    )
    assert audit is not None
    assert audit.metadata_json["filename"] == "delete-draft.csv"

    published = client.post(
        "/api/admin/imports",
        files={"file": ("keep-published.csv", content, "text/csv")},
    ).json()
    assert client.post(f"/api/admin/imports/{published['id']}/publish").status_code == 200
    rejected = client.delete(f"/api/admin/imports/{published['id']}")
    assert rejected.status_code == 409
    assert rejected.json()["detail"] == "只能删除 draft 状态的导入批次"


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


def test_network_category_can_be_published_to_dashboard(client, admin_user, monkeypatch) -> None:
    monkeypatch.setattr("app.services.importer.LLMClassifier", AlwaysNetworkClassifier)

    login = client.post(
        "/api/admin/auth/login",
        json={"username": "admin", "password": "change-me-test"},
    )
    assert login.status_code == 200

    content = (
        "\ufeff日期,科室,问题描述,区域\n"
        "2026-06-29,内二科,电脑没网络，交换机端口故障，\n"
    )
    uploaded = client.post(
        "/api/admin/imports",
        files={"file": ("weekly-network.csv", content.encode("utf-8"), "text/csv")},
    )
    assert uploaded.status_code == 200
    batch = uploaded.json()
    assert batch["rows"][0]["final_category"] == "网络故障"

    published = client.post(f"/api/admin/imports/{batch['id']}/publish")
    assert published.status_code == 200
    category_pie = published.json()["dashboard"]["charts"]["categoryPie"]
    network_item = next(item for item in category_pie if item["category"] == "网络故障")
    assert network_item["count"] == 1

    dashboard = client.get("/api/public/dashboard", params={"weekKey": "2026-W27"})
    assert dashboard.status_code == 200
    assert dashboard.json()["tickets"][0]["category"] == "网络故障"


def test_admin_uploads_plain_text_weekly_report(client, admin_user, monkeypatch) -> None:
    monkeypatch.setattr("app.services.importer.LLMClassifier", AlwaysPrinterClassifier)

    login = client.post(
        "/api/admin/auth/login",
        json={"username": "admin", "password": "change-me-test"},
    )
    assert login.status_code == 200

    content = (
        "6.22 内二科电脑没网络，5口交换机坏，换新的。 "
        "体检中心卡片打印机打印不出，软件问题，升级软件即可。"
    )
    uploaded = client.post(
        "/api/admin/imports",
        files={"file": ("weekly-2026.txt", content.encode("utf-8"), "text/plain")},
    )

    assert uploaded.status_code == 200
    batch = uploaded.json()
    assert batch["week_key"] == "2026-W26"
    assert batch["total_rows"] == 2
    assert batch["rows"][0]["dept"] == "内二科"
    assert batch["rows"][1]["dept"] == "体检中心"
    assert batch["rows"][1]["final_category"] == "打印机故障与维护"


def test_import_normalizes_confirmed_location_aliases_before_publish(
    client, admin_user, monkeypatch
) -> None:
    monkeypatch.setattr("app.services.importer.LLMClassifier", AlwaysPrinterClassifier)
    login = client.post(
        "/api/admin/auth/login",
        json={"username": "admin", "password": "change-me-test"},
    )
    assert login.status_code == 200

    content = (
        "日期,科室,问题描述,区域\n"
        "2026-06-29,急诊主任办公室,打印机不能打印,\n"
        "2026-06-29,CT1室,显示器不显示,\n"
        "2026-06-29,病案室,复印机卡纸,\n"
    )
    uploaded = client.post(
        "/api/admin/imports",
        files={"file": ("department-aliases.csv", content.encode("utf-8"), "text/csv")},
    )
    assert uploaded.status_code == 200
    rows = uploaded.json()["rows"]
    assert [(row["dept"], row["area"]) for row in rows] == [
        ("急诊科", "主任办公室"),
        ("放射科", "CT1室"),
        ("质控科", "病案室"),
    ]
    assert all(row["department_source"] == "alias" for row in rows)
    assert all(row["validation_status"] == "valid" for row in rows)

    published = client.post(f"/api/admin/imports/{uploaded.json()['id']}/publish")
    assert published.status_code == 200
    dashboard = published.json()["dashboard"]
    assert {item["dept"] for item in dashboard["charts"]["deptBar"]} == {
        "急诊科",
        "放射科",
        "质控科",
    }


def test_department_rename_rebuilds_the_published_snapshot(
    client, admin_user, monkeypatch
) -> None:
    monkeypatch.setattr("app.services.importer.LLMClassifier", AlwaysPrinterClassifier)
    assert client.post(
        "/api/admin/auth/login",
        json={"username": "admin", "password": "change-me-test"},
    ).status_code == 200
    uploaded = client.post(
        "/api/admin/imports",
        files={
            "file": (
                "rename.csv",
                "日期,科室,问题描述\n2026-06-29,骨一科,打印机故障\n".encode(),
                "text/csv",
            )
        },
    ).json()
    assert client.post(f"/api/admin/imports/{uploaded['id']}/publish").status_code == 200

    departments = client.get("/api/admin/departments").json()
    department = next(item for item in departments if item["canonical_name"] == "骨一科")
    renamed = client.patch(
        f"/api/admin/departments/{department['id']}",
        json={"canonical_name": "骨科一科"},
    )
    assert renamed.status_code == 200

    dashboard = client.get("/api/public/dashboard", params={"weekKey": "2026-W27"}).json()
    assert dashboard["tickets"][0]["dept"] == "骨科一科"
    assert dashboard["charts"]["deptBar"][0]["dept"] == "骨科一科"
