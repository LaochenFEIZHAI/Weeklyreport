from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models import AuditLog, Department, DepartmentAlias, ImportRow, Ticket
from app.services.departments import backfill_department_links, seed_department_index
from app.services.snapshots import rebuild_snapshots


def _count(db: Session, model: type) -> int:
    return int(db.scalar(select(func.count()).select_from(model)) or 0)


def normalize_department_data(db: Session) -> dict[str, int]:
    """Seed the department index and normalize legacy rows in one transaction."""
    departments_before = _count(db, Department)
    aliases_before = _count(db, DepartmentAlias)
    unlinked_import_rows = int(
        db.scalar(
            select(func.count())
            .select_from(ImportRow)
            .where(ImportRow.department_id.is_(None))
        )
        or 0
    )
    unlinked_tickets = int(
        db.scalar(
            select(func.count())
            .select_from(Ticket)
            .where(Ticket.department_id.is_(None))
        )
        or 0
    )

    seed_department_index(db)
    departments_added = _count(db, Department) - departments_before
    aliases_added = _count(db, DepartmentAlias) - aliases_before

    backfill_result = {"mapped": 0, "fallback": 0}
    snapshots_rebuilt = 0
    if unlinked_import_rows or unlinked_tickets:
        backfill_result = backfill_department_links(db)
        snapshots_rebuilt = rebuild_snapshots(db)

    changed = bool(
        departments_added or aliases_added or unlinked_import_rows or unlinked_tickets
    )
    result = {
        "departments_added": departments_added,
        "aliases_added": aliases_added,
        "import_rows_backfilled": unlinked_import_rows,
        "tickets_backfilled": unlinked_tickets,
        "mapped": backfill_result["mapped"],
        "fallback": backfill_result["fallback"],
        "snapshots_rebuilt": snapshots_rebuilt,
    }
    if changed:
        db.add(
            AuditLog(
                actor_id=None,
                action="department_index.normalize",
                entity_type="department_index",
                entity_id=None,
                metadata_json=result,
            )
        )
    db.commit()
    return result


def main() -> None:
    with SessionLocal() as db:
        result = normalize_department_data(db)
    print(
        "Department normalization complete: "
        f"departments_added={result['departments_added']}, "
        f"aliases_added={result['aliases_added']}, "
        f"import_rows_backfilled={result['import_rows_backfilled']}, "
        f"tickets_backfilled={result['tickets_backfilled']}, "
        f"fallback={result['fallback']}, "
        f"snapshots_rebuilt={result['snapshots_rebuilt']}"
    )


if __name__ == "__main__":
    main()
