from datetime import UTC, datetime
from io import BytesIO

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_user, require_roles
from app.constants import Category, ImportStatus, Role, RowStatus, WeekVersionStatus
from app.core.config import get_settings
from app.core.security import create_access_token, hash_password, verify_password
from app.db.session import get_db
from app.models import AuditLog, ImportBatch, ImportRow, Ticket, User, WeekVersion
from app.schemas import (
    AuditLogOut,
    ImportBatchOut,
    ImportRowsPatchRequest,
    LoginRequest,
    UserCreate,
    UserOut,
    UserPatch,
    WeekVersionOut,
)
from app.services.audit import write_audit
from app.services.importer import (
    ImportValidationError,
    make_template_csv,
    make_template_xlsx,
    normalize_area,
    parse_import_file,
)
from app.services.snapshots import persist_snapshot
from app.services.week import date_label, week_key_from_date

router = APIRouter(prefix="/api/admin", tags=["admin"])


def serialize_batch(batch: ImportBatch) -> ImportBatchOut:
    return ImportBatchOut.model_validate(batch)


@router.post("/auth/login", response_model=UserOut)
def login(
    payload: LoginRequest,
    response: Response,
    request: Request,
    db: Session = Depends(get_db),
) -> User:
    user = db.scalar(select(User).where(User.username == payload.username))
    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        write_audit(
            db,
            actor=None,
            action="login_failed",
            entity_type="user",
            entity_id=payload.username,
            request=request,
        )
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
        )

    token = create_access_token(str(user.id))
    settings = get_settings()
    response.set_cookie(
        settings.session_cookie_name,
        token,
        httponly=True,
        samesite="lax",
        max_age=settings.jwt_expire_minutes * 60,
    )
    write_audit(
        db,
        actor=user,
        action="login",
        entity_type="user",
        entity_id=user.id,
        request=request,
    )
    db.commit()
    return user


@router.post("/auth/logout")
def logout(
    response: Response,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict[str, bool]:
    response.delete_cookie(get_settings().session_cookie_name)
    write_audit(
        db,
        actor=user,
        action="logout",
        entity_type="user",
        entity_id=user.id,
        request=request,
    )
    db.commit()
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)) -> User:
    return user


@router.get("/import-template")
def download_template(
    format: str = Query(default="xlsx", pattern="^(xlsx|csv)$"),
) -> StreamingResponse:
    if format == "csv":
        return StreamingResponse(
            BytesIO(make_template_csv()),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=weeklyreport-template.csv"},
        )
    return StreamingResponse(
        BytesIO(make_template_xlsx()),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=weeklyreport-template.xlsx"},
    )


@router.post("/imports", response_model=ImportBatchOut)
async def create_import(
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.ADMIN, Role.EDITOR)),
) -> ImportBatchOut:
    content = await file.read()
    try:
        parsed = await parse_import_file(filename=file.filename or "upload", content=content)
    except ImportValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    batch = ImportBatch(
        filename=file.filename or "upload",
        file_sha256=parsed.file_sha256,
        status=ImportStatus.DRAFT,
        week_key=parsed.week_key,
        total_rows=len(parsed.rows),
        error_count=parsed.error_count,
        uploaded_by_id=user.id,
    )
    db.add(batch)
    db.flush()
    for row in parsed.rows:
        db.add(
            ImportRow(
                batch_id=batch.id,
                source_row_no=row.source_row_no,
                ticket_date=row.ticket_date,
                week_key=row.week_key,
                dept=row.dept,
                area=row.area,
                desc=row.desc,
                model_category=row.model_category,
                model_confidence=row.model_confidence,
                model_reason=row.model_reason,
                final_category=row.final_category,
                validation_status=row.validation_status,
                validation_errors=row.validation_errors,
            )
        )
    write_audit(
        db,
        actor=user,
        action="import_uploaded",
        entity_type="import_batch",
        entity_id=batch.id,
        metadata={
            "filename": batch.filename,
            "weekKey": batch.week_key,
            "rows": batch.total_rows,
        },
        request=request,
    )
    db.commit()
    db.refresh(batch)
    return serialize_batch(
        db.scalar(
            select(ImportBatch)
            .options(selectinload(ImportBatch.rows))
            .where(ImportBatch.id == batch.id)
        )
    )


@router.get("/imports", response_model=list[ImportBatchOut])
def list_imports(
    week_key: str | None = Query(default=None, alias="weekKey"),
    import_status: ImportStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(Role.ADMIN, Role.EDITOR, Role.VIEWER)),
) -> list[ImportBatch]:
    statement = select(ImportBatch).options(selectinload(ImportBatch.rows))
    if week_key:
        statement = statement.where(ImportBatch.week_key == week_key)
    if import_status:
        statement = statement.where(ImportBatch.status == import_status)
    return db.scalars(statement.order_by(ImportBatch.created_at.desc()).limit(limit)).all()


@router.get("/imports/{batch_id}", response_model=ImportBatchOut)
def get_import(
    batch_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(Role.ADMIN, Role.EDITOR, Role.VIEWER)),
) -> ImportBatchOut:
    batch = db.scalar(
        select(ImportBatch)
        .options(selectinload(ImportBatch.rows))
        .where(ImportBatch.id == batch_id)
    )
    if not batch:
        raise HTTPException(status_code=404, detail="导入批次不存在")
    return serialize_batch(batch)


@router.patch("/imports/{batch_id}/rows", response_model=ImportBatchOut)
def patch_import_rows(
    batch_id: int,
    payload: ImportRowsPatchRequest,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.ADMIN, Role.EDITOR)),
) -> ImportBatchOut:
    batch = db.scalar(
        select(ImportBatch)
        .options(selectinload(ImportBatch.rows))
        .where(ImportBatch.id == batch_id)
    )
    if not batch:
        raise HTTPException(status_code=404, detail="导入批次不存在")
    if batch.status != ImportStatus.DRAFT:
        raise HTTPException(status_code=400, detail="只有草稿批次可以修正")

    row_map = {row.id: row for row in batch.rows}
    for patch in payload.rows:
        row = row_map.get(patch.id)
        if not row:
            raise HTTPException(status_code=404, detail=f"导入行不存在：{patch.id}")
        if patch.ticket_date is not None:
            row.ticket_date = patch.ticket_date
            row.week_key = week_key_from_date(patch.ticket_date)
        if patch.dept is not None:
            row.dept = patch.dept.strip()
        if patch.area is not None:
            row.area = normalize_area(patch.area)
        if patch.desc is not None:
            row.desc = patch.desc.strip()
        if patch.final_category is not None:
            row.final_category = patch.final_category

        errors: list[str] = []
        if row.ticket_date is None:
            errors.append("日期必须为 YYYY-MM-DD")
        if row.week_key != batch.week_key:
            errors.append("修正后的日期不能跨周")
        if not row.dept:
            errors.append("科室不能为空")
        if not row.desc:
            errors.append("问题描述不能为空")
        if not row.final_category:
            errors.append("分类不能为空")
        row.validation_errors = errors
        row.validation_status = RowStatus.INVALID if errors else RowStatus.VALID

    batch.error_count = sum(row.validation_status != RowStatus.VALID for row in batch.rows)
    write_audit(
        db,
        actor=user,
        action="import_rows_patched",
        entity_type="import_batch",
        entity_id=batch.id,
        metadata={"rowIds": [row.id for row in payload.rows]},
        request=request,
    )
    db.commit()
    db.refresh(batch)
    return serialize_batch(batch)


@router.post("/imports/{batch_id}/publish")
def publish_import(
    batch_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.ADMIN, Role.EDITOR)),
) -> dict:
    batch = db.scalar(
        select(ImportBatch)
        .options(selectinload(ImportBatch.rows))
        .where(ImportBatch.id == batch_id)
    )
    if not batch:
        raise HTTPException(status_code=404, detail="导入批次不存在")
    if batch.status != ImportStatus.DRAFT:
        raise HTTPException(status_code=400, detail="只有草稿批次可以发布")
    invalid_rows = [
        row
        for row in batch.rows
        if row.validation_status != RowStatus.VALID or not row.final_category
    ]
    if invalid_rows:
        raise HTTPException(
            status_code=400,
            detail="存在未确认或无效的导入行，不能发布",
        )
    if not batch.week_key:
        raise HTTPException(status_code=400, detail="批次缺少周次信息")

    active_versions = db.scalars(
        select(WeekVersion).where(
            WeekVersion.week_key == batch.week_key, WeekVersion.status == WeekVersionStatus.ACTIVE
        )
    ).all()
    now = datetime.now(UTC)
    for version in active_versions:
        version.status = WeekVersionStatus.ARCHIVED
        version.archived_at = now

    next_version_no = (
        db.scalar(
            select(func.max(WeekVersion.version_no)).where(
                WeekVersion.week_key == batch.week_key
            )
        )
        or 0
    ) + 1
    version = WeekVersion(
        week_key=batch.week_key,
        version_no=next_version_no,
        status=WeekVersionStatus.ACTIVE,
        batch_id=batch.id,
        ticket_count=len(batch.rows),
        published_by_id=user.id,
    )
    db.add(version)
    db.flush()

    for row in batch.rows:
        db.add(
            Ticket(
                week_version_id=version.id,
                source_row_no=row.source_row_no,
                ticket_date=row.ticket_date,
                date_label=date_label(row.ticket_date),
                dept=row.dept,
                area=row.area,
                category=row.final_category,
                desc=row.desc,
            )
        )
    batch.status = ImportStatus.PUBLISHED
    batch.published_at = now
    batch.published_by_id = user.id
    db.flush()
    payload = persist_snapshot(db, version)
    write_audit(
        db,
        actor=user,
        action="import_published",
        entity_type="week_version",
        entity_id=version.id,
        metadata={
            "batchId": batch.id,
            "weekKey": batch.week_key,
            "versionNo": version.version_no,
        },
        request=request,
    )
    db.commit()
    return {"version": WeekVersionOut.model_validate(version), "dashboard": payload}


@router.get("/week-versions", response_model=list[WeekVersionOut])
def list_week_versions(
    week_key: str = Query(alias="weekKey"),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(Role.ADMIN, Role.EDITOR, Role.VIEWER)),
) -> list[WeekVersion]:
    return db.scalars(
        select(WeekVersion)
        .where(WeekVersion.week_key == week_key)
        .order_by(WeekVersion.version_no.desc())
    ).all()


@router.post("/week-versions/{version_id}/rollback")
def rollback_week_version(
    version_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.ADMIN)),
) -> dict:
    target = db.get(WeekVersion, version_id)
    if not target:
        raise HTTPException(status_code=404, detail="版本不存在")
    now = datetime.now(UTC)
    active_versions = db.scalars(
        select(WeekVersion).where(
            WeekVersion.week_key == target.week_key, WeekVersion.status == WeekVersionStatus.ACTIVE
        )
    ).all()
    for version in active_versions:
        if version.id != target.id:
            version.status = WeekVersionStatus.ARCHIVED
            version.archived_at = now
    target.status = WeekVersionStatus.ACTIVE
    target.archived_at = None
    db.flush()
    payload = persist_snapshot(db, target)
    write_audit(
        db,
        actor=user,
        action="week_version_rollback",
        entity_type="week_version",
        entity_id=target.id,
        metadata={"weekKey": target.week_key, "versionNo": target.version_no},
        request=request,
    )
    db.commit()
    return {"version": WeekVersionOut.model_validate(target), "dashboard": payload}


@router.get("/audit-logs", response_model=list[AuditLogOut])
def list_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(Role.ADMIN, Role.EDITOR, Role.VIEWER)),
) -> list[AuditLog]:
    return db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit)).all()


@router.get("/users", response_model=list[UserOut])
def list_users(
    db: Session = Depends(get_db), _: User = Depends(require_roles(Role.ADMIN))
) -> list[User]:
    return db.scalars(select(User).order_by(User.id)).all()


@router.post("/users", response_model=UserOut)
def create_user(
    payload: UserCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.ADMIN)),
) -> User:
    if db.scalar(select(User).where(User.username == payload.username)):
        raise HTTPException(status_code=409, detail="用户名已存在")
    created = User(
        username=payload.username,
        password_hash=hash_password(payload.password),
        role=payload.role,
        is_active=payload.is_active,
    )
    db.add(created)
    db.flush()
    write_audit(
        db,
        actor=user,
        action="user_created",
        entity_type="user",
        entity_id=created.id,
        metadata={"username": created.username, "role": created.role.value},
        request=request,
    )
    db.commit()
    db.refresh(created)
    return created


@router.patch("/users/{user_id}", response_model=UserOut)
def patch_user(
    user_id: int,
    payload: UserPatch,
    request: Request,
    db: Session = Depends(get_db),
    actor: User = Depends(require_roles(Role.ADMIN)),
) -> User:
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(status_code=404, detail="用户不存在")
    if payload.password is not None:
        target.password_hash = hash_password(payload.password)
    if payload.role is not None:
        target.role = payload.role
    if payload.is_active is not None:
        target.is_active = payload.is_active
    write_audit(
        db,
        actor=actor,
        action="user_updated",
        entity_type="user",
        entity_id=target.id,
        metadata={"username": target.username},
        request=request,
    )
    db.commit()
    db.refresh(target)
    return target
