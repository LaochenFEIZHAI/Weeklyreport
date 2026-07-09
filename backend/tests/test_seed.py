from sqlalchemy import func, select

from app.models import ImportRow, Ticket, User, WeekVersion
from app.scripts.seed import DEMO_TICKETS, DEMO_WEEK_KEY, seed_database


def test_seed_database_is_idempotent(db_session) -> None:
    first = seed_database(db_session)
    second = seed_database(db_session)

    assert first == second
    assert first["admin_username"] == "admin"
    assert first["demo_week_key"] == DEMO_WEEK_KEY
    assert first["demo_ticket_count"] == len(DEMO_TICKETS)
    assert db_session.scalar(select(func.count()).select_from(User)) == 1
    assert db_session.scalar(select(func.count()).select_from(WeekVersion)) == 1
    assert db_session.scalar(select(func.count()).select_from(ImportRow)) == len(DEMO_TICKETS)
    assert db_session.scalar(select(func.count()).select_from(Ticket)) == len(DEMO_TICKETS)
