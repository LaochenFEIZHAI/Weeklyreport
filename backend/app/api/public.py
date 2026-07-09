from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.constants import WeekVersionStatus
from app.db.session import get_db
from app.models import DashboardSnapshot, WeekVersion
from app.services.cache import DashboardCache, dashboard_cache_key, weeks_cache_key
from app.services.snapshots import empty_dashboard_payload, get_active_week_version
from app.services.week import build_week_window, week_dates, week_range_label

router = APIRouter(prefix="/api/public", tags=["public"])


@router.get("/weeks")
def list_weeks(db: Session = Depends(get_db)) -> list[dict]:
    cache = DashboardCache()
    cached = cache.get_json(weeks_cache_key())
    if cached and isinstance(cached.get("weeks"), list):
        return cached["weeks"]

    active_versions = db.scalars(
        select(WeekVersion).where(WeekVersion.status == WeekVersionStatus.ACTIVE)
    ).all()
    totals = {version.week_key: version.ticket_count for version in active_versions}
    latest = sorted(totals)[-1] if totals else None
    weeks = [
        {
            "key": key,
            "range": week_range_label(key),
            "dates": week_dates(key),
            "hasData": key in totals,
            "total": totals.get(key, 0),
            "isLatestWithData": key == latest,
        }
        for key in build_week_window(list(totals.keys()))
    ]
    cache.set_json(weeks_cache_key(), {"weeks": weeks})
    return weeks


@router.get("/dashboard")
def get_dashboard(
    week_key: str | None = Query(default=None, alias="weekKey"), db: Session = Depends(get_db)
) -> dict:
    if week_key is None:
        latest = db.scalar(
            select(WeekVersion.week_key)
            .where(WeekVersion.status == WeekVersionStatus.ACTIVE)
            .order_by(WeekVersion.week_key.desc())
            .limit(1)
        )
        if latest is None:
            raise HTTPException(status_code=404, detail="暂无已发布周报数据")
        week_key = latest

    cache = DashboardCache()
    cached = cache.get_json(dashboard_cache_key(week_key))
    if cached:
        return cached

    active = get_active_week_version(db, week_key)
    if not active:
        return empty_dashboard_payload(week_key)
    snapshot = db.scalar(
        select(DashboardSnapshot).where(DashboardSnapshot.week_version_id == active.id)
    )
    if not snapshot:
        return empty_dashboard_payload(week_key)
    cache.set_json(dashboard_cache_key(week_key), snapshot.payload_json)
    return snapshot.payload_json

