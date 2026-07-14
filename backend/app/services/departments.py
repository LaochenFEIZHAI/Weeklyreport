import re
import unicodedata
from dataclasses import dataclass
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.constants import AREA_EMPTY, DepartmentSource
from app.core.config import get_settings
from app.models import Department, DepartmentAlias, ImportRow, Ticket
from app.services.classifier import DepartmentClassificationResult, LLMDepartmentClassifier


FALLBACK_DEPARTMENT_NAME = "未分类科室"
UNKNOWN_RAW_DEPARTMENTS = {"", "未标明科室", FALLBACK_DEPARTMENT_NAME}
FACILITY_PREFIX_RE = re.compile(r"^(?:188医院)+", re.IGNORECASE)
ACTION_PREFIX_RE = re.compile(r"^(?:修理|维修|更换|安装|借|拿回|送回|测试|排查)+")
AREA_BEFORE_RE = re.compile(r"(?:门诊)?\d+楼$")
AREA_AFTER_RE = re.compile(
    r"^[（(\s]*"
    r"(?P<area>(?:(?:门诊)?\d+楼)?(?:"
    r"主任办公室|处长办公室|大办公室|护士站|医生站|工作站|仓库|前台|诊室|"
    r"自助报告|第二组|专家|护理|大门|分诊处|学习室"
    r"))"
)


@dataclass(frozen=True)
class SeedAlias:
    alias: str
    area_hint: str | None = None


@dataclass(frozen=True)
class SeedDepartment:
    canonical_name: str
    aliases: tuple[SeedAlias, ...] = ()
    is_fallback: bool = False


INITIAL_DEPARTMENTS: tuple[SeedDepartment, ...] = (
    SeedDepartment("骨一科", (SeedAlias("骨科1楼"),)),
    SeedDepartment("骨二科"),
    SeedDepartment("骨三科"),
    SeedDepartment("骨四科", (SeedAlias("骨四"),)),
    SeedDepartment("烧伤科"),
    SeedDepartment("检验科"),
    SeedDepartment(
        "急诊科",
        (
            SeedAlias("急诊室"),
            SeedAlias("急诊主任办公室", "主任办公室"),
        ),
    ),
    SeedDepartment("心理科"),
    SeedDepartment("皮肤科", (SeedAlias("门诊皮肤科"),)),
    SeedDepartment("普外科"),
    SeedDepartment("药剂科"),
    SeedDepartment("内二科", (SeedAlias("内二"),)),
    SeedDepartment("信息科"),
    SeedDepartment(
        "质控科",
        (
            SeedAlias("病案室", "病案室"),
            SeedAlias("质量管理处"),
        ),
    ),
    SeedDepartment(
        "放射科",
        (
            SeedAlias("CT"),
            SeedAlias("CT室", "CT室"),
            SeedAlias("CT1室", "CT1室"),
            SeedAlias("X光", "X光"),
            SeedAlias("X光前台", "X光前台"),
            SeedAlias("放射科X光大办公室", "X光大办公室"),
            SeedAlias("影像科"),
        ),
    ),
    SeedDepartment("体检中心"),
    SeedDepartment("重症医学科", (SeedAlias("ICU", "ICU"),)),
    SeedDepartment("肾内科", (SeedAlias("血透室", "血透室"),)),
    SeedDepartment("消化内科", (SeedAlias("胃镜室", "胃镜室"),)),
    SeedDepartment("放疗中心"),
    SeedDepartment("特诊科", (SeedAlias("特诊前台", "前台"),)),
    SeedDepartment(
        "门诊部",
        (
            SeedAlias("门诊"),
            SeedAlias("门诊大门", "大门"),
            SeedAlias("分诊处", "分诊处"),
            SeedAlias("门诊分诊处", "分诊处"),
            SeedAlias("楼门诊分诊处", "分诊处"),
            SeedAlias("2楼分诊处", "2楼分诊处"),
        ),
    ),
    SeedDepartment("文印室", (SeedAlias("六印室"),)),
    SeedDepartment("深蓝书吧", (SeedAlias("深蓝书包"),)),
    SeedDepartment(
        "训练中心",
        (
            SeedAlias("门诊5楼训练中心", "门诊5楼"),
            SeedAlias("5楼训练中心", "5楼"),
        ),
    ),
    SeedDepartment("护理部"),
    SeedDepartment("政治处"),
    SeedDepartment("保障处"),
    SeedDepartment("卫勤处"),
    SeedDepartment("收费室"),
    SeedDepartment("为军服务办"),
    SeedDepartment(FALLBACK_DEPARTMENT_NAME, is_fallback=True),
)


@dataclass(frozen=True)
class DepartmentResolution:
    department_id: int
    dept: str
    area: str
    source: DepartmentSource
    confidence: float | None
    reason: str | None
    needs_review: bool


class DepartmentClassifier(Protocol):
    async def classify_department(
        self, *, desc: str, raw_dept: str, candidates: list[str]
    ) -> DepartmentClassificationResult: ...


def normalize_department_alias(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value or "").casefold()
    return "".join(char for char in normalized if char.isalnum())


def clean_department_text(value: str) -> str:
    cleaned = unicodedata.normalize("NFKC", value or "").strip(" ，,。；;：:")
    cleaned = FACILITY_PREFIX_RE.sub("", cleaned).strip()
    return ACTION_PREFIX_RE.sub("", cleaned).strip()


def _alias_matches_text(value: str, alias: DepartmentAlias) -> bool:
    cleaned = unicodedata.normalize("NFKC", clean_department_text(value)).casefold()
    if alias.normalized_alias.isascii() and alias.normalized_alias.isalnum():
        pattern = rf"(?<![a-z0-9]){re.escape(alias.normalized_alias)}(?![a-z])"
        return re.search(pattern, cleaned) is not None
    return alias.normalized_alias in normalize_department_alias(cleaned)


def seed_department_index(db: Session) -> list[Department]:
    departments = {
        department.canonical_name: department
        for department in db.scalars(select(Department).options(selectinload(Department.aliases))).all()
    }
    aliases = {
        alias.normalized_alias: alias
        for alias in db.scalars(select(DepartmentAlias)).all()
    }

    for spec in INITIAL_DEPARTMENTS:
        department = departments.get(spec.canonical_name)
        if department is None:
            department = Department(
                canonical_name=spec.canonical_name,
                is_active=True,
                is_fallback=spec.is_fallback,
            )
            db.add(department)
            db.flush()
            departments[spec.canonical_name] = department
        elif spec.is_fallback:
            department.is_fallback = True

        for seed_alias in (SeedAlias(spec.canonical_name), *spec.aliases):
            normalized = normalize_department_alias(seed_alias.alias)
            existing = aliases.get(normalized)
            if existing is not None:
                if existing.department_id != department.id:
                    raise ValueError(f"科室别名冲突：{seed_alias.alias}")
                if existing.area_hint is None and seed_alias.area_hint is not None:
                    existing.area_hint = seed_alias.area_hint
                continue
            alias = DepartmentAlias(
                department_id=department.id,
                alias=seed_alias.alias,
                normalized_alias=normalized,
                area_hint=seed_alias.area_hint,
            )
            db.add(alias)
            aliases[normalized] = alias
    db.flush()
    return list(departments.values())


def ensure_department_index(db: Session) -> None:
    if db.scalar(select(Department.id).limit(1)) is None:
        seed_department_index(db)


def get_fallback_department(db: Session) -> Department:
    department = db.scalar(select(Department).where(Department.is_fallback.is_(True)))
    if department is None:
        seed_department_index(db)
        department = db.scalar(select(Department).where(Department.is_fallback.is_(True)))
    if department is None:  # pragma: no cover - seed data always includes it
        raise RuntimeError("缺少未分类科室")
    return department


def find_department_by_text(
    db: Session, value: str, *, active_only: bool = True
) -> Department | None:
    normalized = normalize_department_alias(value)
    if not normalized:
        return None
    statement = select(DepartmentAlias).options(selectinload(DepartmentAlias.department))
    if active_only:
        statement = statement.join(Department).where(Department.is_active.is_(True))
    aliases = [alias for alias in db.scalars(statement).all() if _alias_matches_text(value, alias)]
    if not aliases:
        return None
    longest = max(len(alias.normalized_alias) for alias in aliases)
    winners = [alias for alias in aliases if len(alias.normalized_alias) == longest]
    if len({alias.department_id for alias in winners}) != 1:
        return None
    return winners[0].department


def _join_area(*parts: str | None) -> str:
    values: list[str] = []
    for part in parts:
        value = (part or "").strip(" ，,。；;：:/")
        if value and value not in values:
            values.append(value)
    return "".join(values) if values else AREA_EMPTY


def _area_from_alias(raw_dept: str, alias: DepartmentAlias) -> str:
    cleaned = clean_department_text(raw_dept)
    folded = cleaned.casefold()
    alias_text = unicodedata.normalize("NFKC", alias.alias)
    position = folded.find(alias_text.casefold())
    before = ""
    after = ""
    if position >= 0:
        before_candidate = cleaned[:position].strip(" ，,。；;：:（）()")
        if AREA_BEFORE_RE.search(before_candidate):
            before = before_candidate
        tail = cleaned[position + len(alias_text) :]
        area_match = AREA_AFTER_RE.match(tail)
        if area_match:
            after = area_match.group("area")
    return _join_area(alias.area_hint, before, after)


class DepartmentResolver:
    def __init__(
        self,
        db: Session,
        classifier: DepartmentClassifier | None = None,
    ) -> None:
        self.db = db
        self.classifier = classifier or LLMDepartmentClassifier()
        self.departments = db.scalars(
            select(Department)
            .options(selectinload(Department.aliases))
            .where(Department.is_active.is_(True))
            .order_by(Department.canonical_name)
        ).all()
        if not self.departments:
            seed_department_index(db)
            self.departments = db.scalars(
                select(Department)
                .options(selectinload(Department.aliases))
                .where(Department.is_active.is_(True))
                .order_by(Department.canonical_name)
            ).all()
        self.fallback = next(
            (department for department in self.departments if department.is_fallback),
            get_fallback_department(db),
        )
        self.aliases = sorted(
            (alias for department in self.departments for alias in department.aliases),
            key=lambda alias: len(alias.normalized_alias),
            reverse=True,
        )

    def _alias_matches(self, value: str) -> list[DepartmentAlias]:
        if not normalize_department_alias(clean_department_text(value)):
            return []
        return [alias for alias in self.aliases if _alias_matches_text(value, alias)]

    def _deterministic_match(
        self, raw_dept: str, desc: str, *, is_unstructured: bool
    ) -> DepartmentAlias | None:
        raw_matches = self._alias_matches(raw_dept)
        if raw_matches:
            longest = len(raw_matches[0].normalized_alias)
            winners = [match for match in raw_matches if len(match.normalized_alias) == longest]
            if len({winner.department_id for winner in winners}) == 1:
                winner = winners[0]
                if not is_unstructured or all(
                    match.department_id == winner.department_id
                    or match.normalized_alias in winner.normalized_alias
                    for match in raw_matches
                ):
                    return winner

        matches = self._alias_matches(desc if is_unstructured else raw_dept)
        department_ids = {match.department_id for match in matches}
        if len(department_ids) != 1:
            return None
        return matches[0]

    async def resolve(
        self,
        *,
        raw_dept: str,
        desc: str,
        area: str,
        is_unstructured: bool = False,
    ) -> DepartmentResolution:
        cleaned_raw = clean_department_text(raw_dept)
        if clean_department_text(desc).startswith("办公楼") or cleaned_raw.startswith("办公楼"):
            fallback_area = cleaned_raw if cleaned_raw not in UNKNOWN_RAW_DEPARTMENTS else AREA_EMPTY
            return DepartmentResolution(
                self.fallback.id,
                self.fallback.canonical_name,
                _join_area(area if area != AREA_EMPTY else None, fallback_area),
                DepartmentSource.FALLBACK,
                1.0,
                "办公楼地点按规则进入未分类科室",
                True,
            )

        alias = self._deterministic_match(raw_dept, desc, is_unstructured=is_unstructured)
        if alias is not None:
            department = next(item for item in self.departments if item.id == alias.department_id)
            resolved_area = area if area and area != AREA_EMPTY else _area_from_alias(raw_dept, alias)
            needs_review = department.is_fallback
            return DepartmentResolution(
                department.id,
                department.canonical_name,
                resolved_area,
                DepartmentSource.FALLBACK if needs_review else DepartmentSource.ALIAS,
                1.0,
                f"命中科室别名：{alias.alias}",
                needs_review,
            )

        candidates = [
            department.canonical_name
            for department in self.departments
            if not department.is_fallback
        ]
        result = await self.classifier.classify_department(
            desc=desc,
            raw_dept=raw_dept,
            candidates=candidates,
        )
        department = next(
            (
                item
                for item in self.departments
                if item.canonical_name == result.department and not item.is_fallback
            ),
            None,
        )
        threshold = get_settings().llm_confidence_threshold
        if department is not None and result.confidence is not None and result.confidence >= threshold:
            llm_area = area
            if area == AREA_EMPTY and cleaned_raw not in UNKNOWN_RAW_DEPARTMENTS:
                if normalize_department_alias(cleaned_raw) != normalize_department_alias(
                    department.canonical_name
                ):
                    llm_area = cleaned_raw
            return DepartmentResolution(
                department.id,
                department.canonical_name,
                llm_area if llm_area else AREA_EMPTY,
                DepartmentSource.LLM,
                result.confidence,
                result.reason,
                False,
            )

        original_area = cleaned_raw if cleaned_raw not in UNKNOWN_RAW_DEPARTMENTS else None
        return DepartmentResolution(
            self.fallback.id,
            self.fallback.canonical_name,
            _join_area(area if area != AREA_EMPTY else None, original_area),
            DepartmentSource.FALLBACK,
            result.confidence,
            result.reason or "科室别名未命中，需要人工确认",
            True,
        )


def backfill_department_links(db: Session) -> dict[str, int]:
    seed_department_index(db)
    fallback = get_fallback_department(db)
    mapped = 0
    fallback_count = 0

    for row in db.scalars(select(ImportRow)).all():
        original_dept = row.dept
        department = find_department_by_text(db, row.dept, active_only=False)
        if department is None:
            original = row.dept.strip()
            department = fallback
            row.area = _join_area(f"原科室：{original}" if original else None, row.area)
            row.department_source = DepartmentSource.FALLBACK
            row.department_reason = "历史科室未命中索引"
            fallback_count += 1
        else:
            aliases = [
                alias
                for alias in department.aliases
                if _alias_matches_text(original_dept, alias)
            ]
            if aliases:
                alias = max(aliases, key=lambda item: len(item.normalized_alias))
                if row.area == AREA_EMPTY:
                    row.area = _area_from_alias(original_dept, alias)
            row.department_source = DepartmentSource.ALIAS
            row.department_reason = "历史数据按科室索引规范化"
            mapped += 1
        row.department_id = department.id
        row.department_confidence = 1.0
        row.dept = department.canonical_name

    for ticket in db.scalars(select(Ticket)).all():
        original_dept = ticket.dept
        department = find_department_by_text(db, ticket.dept, active_only=False)
        if department is None:
            original = ticket.dept.strip()
            department = fallback
            ticket.area = _join_area(f"原科室：{original}" if original else None, ticket.area)
            fallback_count += 1
        else:
            aliases = [
                alias
                for alias in department.aliases
                if _alias_matches_text(original_dept, alias)
            ]
            if aliases:
                alias = max(aliases, key=lambda item: len(item.normalized_alias))
                if ticket.area == AREA_EMPTY:
                    ticket.area = _area_from_alias(original_dept, alias)
            mapped += 1
        ticket.department_id = department.id
        ticket.dept = department.canonical_name

    db.flush()
    return {"mapped": mapped, "fallback": fallback_count}
