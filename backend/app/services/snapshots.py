from collections import defaultdict
from datetime import date
from typing import Any, Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.constants import CATEGORIES, Category, WeekVersionStatus
from app.models import DashboardSnapshot, Ticket, WeekVersion
from app.services.cache import DashboardCache, dashboard_cache_key, weeks_cache_key
from app.services.week import date_label, week_dates, week_range_label


def empty_dashboard_payload(week_key: str) -> dict[str, Any]:
    return {
        "week": {
            "key": week_key,
            "range": week_range_label(week_key),
            "total": 0,
            "hasData": False,
            "dates": [{**day, "hasData": False} for day in week_dates(week_key)],
        },
        "categories": [{"name": category.value, "count": 0} for category in CATEGORIES],
        "charts": {"categoryPie": [], "dateBar": [], "deptBar": []},
        "tickets": [],
    }


def build_dashboard_payload(week_key: str, tickets: Iterable[Ticket]) -> dict[str, Any]:
    ticket_list = list(tickets)
    if not ticket_list:
        return empty_dashboard_payload(week_key)

    category_counts = {category.value: 0 for category in CATEGORIES}
    date_counts: dict[date, dict[str, int]] = defaultdict(lambda: {category.value: 0 for category in CATEGORIES})
    dept_counts: dict[str, dict[str, Any]] = {}
    ticket_payloads: list[dict[str, Any]] = []
    active_dates: set[str] = set()

    for ticket in ticket_list:
        category = Category(ticket.category).value
        category_counts[category] += 1
        date_counts[ticket.ticket_date][category] += 1
        active_dates.add(ticket.ticket_date.isoformat())
        dept_bucket = dept_counts.setdefault(
            ticket.dept,
            {
                "dept": ticket.dept,
                "total": 0,
                "categories": {cat.value: 0 for cat in CATEGORIES},
                "areas": defaultdict(int),
            },
        )
        dept_bucket["total"] += 1
        dept_bucket["categories"][category] += 1
        dept_bucket["areas"][ticket.area] += 1
        ticket_payloads.append(
            {
                "id": ticket.id,
                "week": week_key,
                "date": ticket.date_label,
                "dateISO": ticket.ticket_date.isoformat(),
                "dept": ticket.dept,
                "area": ticket.area,
                "category": category,
                "desc": ticket.desc,
            }
        )

    date_bar = []
    for value in sorted(date_counts):
        categories = date_counts[value]
        total = sum(categories.values())
        if total == 0:
            continue
        date_bar.append(
            {
                "dateISO": value.isoformat(),
                "dateLabel": date_label(value),
                "total": total,
                "categories": categories,
            }
        )

    dept_bar = []
    for bucket in sorted(dept_counts.values(), key=lambda item: item["total"]):
        dept_bar.append(
            {
                "dept": bucket["dept"],
                "total": bucket["total"],
                "categories": bucket["categories"],
                "areas": [
                    {"area": area, "count": count}
                    for area, count in sorted(bucket["areas"].items(), key=lambda item: item[1], reverse=True)
                ],
            }
        )

    return {
        "week": {
            "key": week_key,
            "range": week_range_label(week_key),
            "total": len(ticket_list),
            "hasData": True,
            "dates": [{**day, "hasData": day["iso"] in active_dates} for day in week_dates(week_key)],
        },
        "categories": [{"name": category.value, "count": category_counts[category.value]} for category in CATEGORIES],
        "charts": {
            "categoryPie": [
                {"category": category.value, "count": category_counts[category.value]} for category in CATEGORIES
            ],
            "dateBar": date_bar,
            "deptBar": dept_bar,
        },
        "tickets": sorted(ticket_payloads, key=lambda item: (item["dateISO"], item["id"])),
    }


def persist_snapshot(db: Session, week_version: WeekVersion) -> dict[str, Any]:
    tickets = db.scalars(
        select(Ticket).where(Ticket.week_version_id == week_version.id).order_by(Ticket.ticket_date, Ticket.id)
    ).all()
    payload = build_dashboard_payload(week_version.week_key, tickets)
    snapshot = db.scalar(
        select(DashboardSnapshot).where(DashboardSnapshot.week_version_id == week_version.id)
    )
    if snapshot:
        snapshot.payload_json = payload
    else:
        snapshot = DashboardSnapshot(
            week_key=week_version.week_key,
            week_version_id=week_version.id,
            payload_json=payload,
        )
        db.add(snapshot)
    cache = DashboardCache()
    if week_version.status == WeekVersionStatus.ACTIVE:
        cache.set_json(dashboard_cache_key(week_version.week_key), payload)
    cache.delete(weeks_cache_key())
    return payload


def rebuild_snapshots(db: Session, *, department_id: int | None = None) -> int:
    statement = select(WeekVersion).join(Ticket)
    if department_id is not None:
        statement = statement.where(Ticket.department_id == department_id)
    versions = db.scalars(statement.distinct().order_by(WeekVersion.id)).all()
    cache = DashboardCache()
    cache.delete(
        weeks_cache_key(),
        *(dashboard_cache_key(version.week_key) for version in versions),
    )
    for version in versions:
        persist_snapshot(db, version)
    return len(versions)


def get_active_week_version(db: Session, week_key: str) -> WeekVersion | None:
    return db.scalar(
        select(WeekVersion).where(
            WeekVersion.week_key == week_key, WeekVersion.status == WeekVersionStatus.ACTIVE
        )
    )
