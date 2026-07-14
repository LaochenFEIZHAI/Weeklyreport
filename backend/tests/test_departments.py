from datetime import date

import pytest
from sqlalchemy import func, select

from app.constants import (
    AREA_EMPTY,
    Category,
    DepartmentSource,
    ImportStatus,
    Role,
    RowStatus,
    WeekVersionStatus,
)
from app.core.security import hash_password
from app.models import (
    AuditLog,
    Department,
    DepartmentAlias,
    ImportBatch,
    ImportRow,
    Ticket,
    User,
    WeekVersion,
)
from app.services.classifier import DepartmentClassificationResult
from app.services.departments import (
    FALLBACK_DEPARTMENT_NAME,
    DepartmentResolver,
    backfill_department_links,
    normalize_department_alias,
    seed_department_index,
)


class UnexpectedDepartmentClassifier:
    async def classify_department(
        self, *, desc: str, raw_dept: str, candidates: list[str]
    ) -> DepartmentClassificationResult:
        raise AssertionError("deterministic aliases must not invoke the department classifier")


class StaticDepartmentClassifier:
    def __init__(
        self,
        department: str | None,
        confidence: float | None,
        reason: str = "测试科室判断",
    ) -> None:
        self.result = DepartmentClassificationResult(department, confidence, reason)
        self.calls: list[dict[str, object]] = []

    async def classify_department(
        self, *, desc: str, raw_dept: str, candidates: list[str]
    ) -> DepartmentClassificationResult:
        self.calls.append(
            {"desc": desc, "raw_dept": raw_dept, "candidates": tuple(candidates)}
        )
        return self.result


def _seed(db_session) -> None:
    seed_department_index(db_session)
    db_session.commit()


def _login(client, username: str, password: str) -> None:
    response = client.post(
        "/api/admin/auth/login",
        json={"username": username, "password": password},
    )
    assert response.status_code == 200


def test_seed_department_index_contains_confirmed_departments_and_aliases(db_session) -> None:
    _seed(db_session)
    alias_count = db_session.scalar(select(func.count()).select_from(DepartmentAlias))
    seed_department_index(db_session)
    db_session.commit()

    departments = db_session.scalars(select(Department)).all()
    assert {department.canonical_name for department in departments} == {
        "骨一科",
        "骨二科",
        "骨三科",
        "骨四科",
        "烧伤科",
        "检验科",
        "急诊科",
        "心理科",
        "皮肤科",
        "普外科",
        "药剂科",
        "内二科",
        "信息科",
        "质控科",
        "放射科",
        "体检中心",
        "重症医学科",
        "肾内科",
        "消化内科",
        "放疗中心",
        "特诊科",
        "门诊部",
        "文印室",
        "深蓝书吧",
        "训练中心",
        "护理部",
        "政治处",
        "保障处",
        "卫勤处",
        "收费室",
        "为军服务办",
        FALLBACK_DEPARTMENT_NAME,
    }
    assert sum(department.is_fallback for department in departments) == 1

    aliases = db_session.execute(
        select(
            DepartmentAlias.normalized_alias,
            Department.canonical_name,
            DepartmentAlias.area_hint,
        ).join(Department)
    ).all()
    alias_map = {
        normalized: (canonical_name, area_hint)
        for normalized, canonical_name, area_hint in aliases
    }
    expected_aliases = {
        "CT": ("放射科", None),
        "CT室": ("放射科", "CT室"),
        "CT1室": ("放射科", "CT1室"),
        "X光": ("放射科", "X光"),
        "X光前台": ("放射科", "X光前台"),
        "影像科": ("放射科", None),
        "病案室": ("质控科", "病案室"),
        "质量管理处": ("质控科", None),
        "ICU": ("重症医学科", "ICU"),
        "血透室": ("肾内科", "血透室"),
        "胃镜室": ("消化内科", "胃镜室"),
        "特诊前台": ("特诊科", "前台"),
        "门诊大门": ("门诊部", "大门"),
        "分诊处": ("门诊部", "分诊处"),
        "六印室": ("文印室", None),
        "深蓝书包": ("深蓝书吧", None),
        "门诊5楼训练中心": ("训练中心", "门诊5楼"),
        "5楼训练中心": ("训练中心", "5楼"),
        "骨科1楼": ("骨一科", None),
        "骨四": ("骨四科", None),
        "急诊室": ("急诊科", None),
        "门诊皮肤科": ("皮肤科", None),
        "内二": ("内二科", None),
    }
    for alias, expected in expected_aliases.items():
        assert alias_map[normalize_department_alias(alias)] == expected

    # Every canonical name is also a usable alias, and reseeding is idempotent.
    for department in departments:
        normalized = normalize_department_alias(department.canonical_name)
        assert alias_map[normalized][0] == department.canonical_name
    assert len(aliases) == alias_count


@pytest.mark.asyncio
async def test_resolver_normalizes_case_width_spaces_prefix_and_prefers_longest_alias(
    db_session,
) -> None:
    _seed(db_session)
    resolver = DepartmentResolver(db_session, UnexpectedDepartmentClassifier())

    assert normalize_department_alias(" Ｃ t １ 室 ") == "ct1室"
    radiology = await resolver.resolve(
        raw_dept="188医院　ｃｔ１室",
        desc="设备无法启动",
        area=AREA_EMPTY,
    )
    training = await resolver.resolve(
        raw_dept="门诊5楼训练中心",
        desc="电脑无法联网",
        area=AREA_EMPTY,
    )

    assert (radiology.dept, radiology.area, radiology.source) == (
        "放射科",
        "CT1室",
        DepartmentSource.ALIAS,
    )
    assert (training.dept, training.area, training.source) == (
        "训练中心",
        "门诊5楼",
        DepartmentSource.ALIAS,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("raw_dept", "expected_dept", "expected_area"),
    [
        ("急诊主任办公室", "急诊科", "主任办公室"),
        ("骨三科护士站", "骨三科", "护士站"),
        ("骨科1楼护理", "骨一科", "护理"),
        ("放射科X光大办公室", "放射科", "X光大办公室"),
    ],
)
async def test_resolver_extracts_area_from_location_aliases(
    db_session,
    raw_dept: str,
    expected_dept: str,
    expected_area: str,
) -> None:
    _seed(db_session)
    resolution = await DepartmentResolver(
        db_session, UnexpectedDepartmentClassifier()
    ).resolve(
        raw_dept=raw_dept,
        desc="打印机无法使用",
        area=AREA_EMPTY,
    )

    assert resolution.dept == expected_dept
    assert resolution.area == expected_area
    assert resolution.confidence == 1.0
    assert resolution.needs_review is False


@pytest.mark.asyncio
async def test_resolver_sends_office_building_locations_to_fallback(db_session) -> None:
    _seed(db_session)
    resolution = await DepartmentResolver(
        db_session, UnexpectedDepartmentClassifier()
    ).resolve(
        raw_dept="188医院办公楼4楼学习室",
        desc="办公楼4楼学习室电脑故障",
        area=AREA_EMPTY,
    )

    assert resolution.dept == FALLBACK_DEPARTMENT_NAME
    assert resolution.area == "办公楼4楼学习室"
    assert resolution.source == DepartmentSource.FALLBACK
    assert resolution.needs_review is True


@pytest.mark.asyncio
async def test_resolver_accepts_only_high_confidence_active_ai_choice(db_session) -> None:
    _seed(db_session)
    inactive = db_session.scalar(
        select(Department).where(Department.canonical_name == "信息科")
    )
    assert inactive is not None
    inactive.is_active = False
    db_session.commit()

    classifier = StaticDepartmentClassifier("肾内科", 0.92, "实际使用科室为肾内科")
    resolution = await DepartmentResolver(db_session, classifier).resolve(
        raw_dept="未标明科室",
        desc="骨一科借出的设备由肾内科使用，现由肾内科报障",
        area=AREA_EMPTY,
        is_unstructured=True,
    )

    assert resolution.dept == "肾内科"
    assert resolution.source == DepartmentSource.LLM
    assert resolution.confidence == 0.92
    assert resolution.reason == "实际使用科室为肾内科"
    assert resolution.needs_review is False
    candidates = classifier.calls[0]["candidates"]
    assert "肾内科" in candidates
    assert "信息科" not in candidates
    assert FALLBACK_DEPARTMENT_NAME not in candidates


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("department", "confidence"),
    [("肾内科", 0.74), ("不存在的科室", 0.99), (None, 0.0)],
)
async def test_resolver_falls_back_for_low_confidence_or_invalid_ai_choice(
    db_session,
    department: str | None,
    confidence: float,
) -> None:
    _seed(db_session)
    resolution = await DepartmentResolver(
        db_session, StaticDepartmentClassifier(department, confidence)
    ).resolve(
        raw_dept="未知点位",
        desc="电脑故障",
        area=AREA_EMPTY,
    )

    assert resolution.dept == FALLBACK_DEPARTMENT_NAME
    assert resolution.area == "未知点位"
    assert resolution.source == DepartmentSource.FALLBACK
    assert resolution.confidence == confidence
    assert resolution.needs_review is True


def test_department_api_is_readable_by_viewer_but_writable_only_by_admin(
    client,
    db_session,
) -> None:
    viewer = User(
        username="department-viewer",
        password_hash=hash_password("viewer-password"),
        role=Role.VIEWER,
        is_active=True,
    )
    db_session.add(viewer)
    db_session.commit()
    _login(client, "department-viewer", "viewer-password")

    response = client.get("/api/admin/departments")
    assert response.status_code == 200
    assert any(item["canonical_name"] == "急诊科" for item in response.json())

    forbidden = client.post(
        "/api/admin/departments",
        json={"canonical_name": "测试科", "aliases": []},
    )
    assert forbidden.status_code == 403


def test_department_api_rejects_normalized_alias_conflicts_and_writes_audit(
    client,
    admin_user,
    db_session,
) -> None:
    _login(client, "admin", "change-me-test")
    assert client.get("/api/admin/departments").status_code == 200

    conflict = client.post(
        "/api/admin/departments",
        json={
            "canonical_name": "测试科",
            "aliases": [{"alias": "Ｃ Ｔ 室", "area_hint": "测试区域"}],
        },
    )
    assert conflict.status_code == 409
    assert "科室别名已存在" in conflict.json()["detail"]

    created = client.post(
        "/api/admin/departments",
        json={
            "canonical_name": "康复科",
            "aliases": [{"alias": "康复门诊", "area_hint": "门诊"}],
        },
    )
    assert created.status_code == 200
    payload = created.json()
    assert payload["canonical_name"] == "康复科"
    assert {alias["alias"] for alias in payload["aliases"]} == {"康复科", "康复门诊"}

    audit = db_session.scalar(
        select(AuditLog).where(
            AuditLog.action == "department_created",
            AuditLog.entity_id == str(payload["id"]),
        )
    )
    assert audit is not None
    assert audit.actor_id == admin_user.id


def test_department_api_can_deactivate_regular_department_but_not_fallback(
    client,
    admin_user,
) -> None:
    _login(client, "admin", "change-me-test")
    departments = client.get("/api/admin/departments").json()
    info = next(item for item in departments if item["canonical_name"] == "信息科")
    fallback = next(item for item in departments if item["is_fallback"])

    deactivated = client.patch(
        f"/api/admin/departments/{info['id']}", json={"is_active": False}
    )
    assert deactivated.status_code == 200
    assert deactivated.json()["is_active"] is False

    protected = client.patch(
        f"/api/admin/departments/{fallback['id']}", json={"is_active": False}
    )
    assert protected.status_code == 400
    assert "不能停用" in protected.json()["detail"]

    renamed = client.patch(
        f"/api/admin/departments/{fallback['id']}",
        json={"canonical_name": "其他科室"},
    )
    assert renamed.status_code == 400
    assert "不能重命名" in renamed.json()["detail"]


def test_backfill_normalizes_history_and_preserves_unknown_department(db_session) -> None:
    batch = ImportBatch(
        filename="history.csv",
        file_sha256="a" * 64,
        status=ImportStatus.DRAFT,
        week_key="2026-W27",
        total_rows=3,
        error_count=0,
    )
    db_session.add(batch)
    db_session.flush()
    rows = [
        ImportRow(
            batch_id=batch.id,
            source_row_no=index,
            ticket_date=date(2026, 6, 29),
            week_key="2026-W27",
            dept=dept,
            area=area,
            desc="历史工单",
            final_category=Category.HARDWARE,
            validation_status=RowStatus.VALID,
            validation_errors=[],
        )
        for index, (dept, area) in enumerate(
            [("门诊", AREA_EMPTY), ("病案室", AREA_EMPTY), ("献血屋", "4楼")],
            start=1,
        )
    ]
    db_session.add_all(rows)

    version = WeekVersion(
        week_key="2026-W27",
        version_no=1,
        status=WeekVersionStatus.ACTIVE,
        batch_id=batch.id,
        ticket_count=2,
    )
    db_session.add(version)
    db_session.flush()
    tickets = [
        Ticket(
            week_version_id=version.id,
            source_row_no=index,
            ticket_date=date(2026, 6, 29),
            date_label="6.29",
            dept=dept,
            area=AREA_EMPTY,
            category=Category.HARDWARE,
            desc="历史已发布工单",
        )
        for index, dept in enumerate(["影像科", "ICU"], start=1)
    ]
    db_session.add_all(tickets)
    db_session.flush()

    counts = backfill_department_links(db_session)
    db_session.flush()

    assert counts == {"mapped": 4, "fallback": 1}
    assert (rows[0].dept, rows[0].department_source) == (
        "门诊部",
        DepartmentSource.ALIAS,
    )
    assert (rows[1].dept, rows[1].area) == ("质控科", "病案室")
    assert rows[2].dept == FALLBACK_DEPARTMENT_NAME
    assert rows[2].department_source == DepartmentSource.FALLBACK
    assert "原科室：献血屋" in rows[2].area
    assert "4楼" in rows[2].area
    assert [ticket.dept for ticket in tickets] == ["放射科", "重症医学科"]
    assert all(row.department_id is not None for row in rows)
    assert all(ticket.department_id is not None for ticket in tickets)

    preserved_area = rows[2].area
    backfill_department_links(db_session)
    assert rows[2].area == preserved_area
