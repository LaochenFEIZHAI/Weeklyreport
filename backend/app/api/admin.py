import asyncio
import json
import logging
import os
from collections.abc import AsyncIterator
from contextlib import suppress
from datetime import UTC, datetime
from io import BytesIO

from fastapi import (
    APIRouter,
    Depends,
    File,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_user, require_roles
from app.constants import (
    DepartmentSource,
    ImportStatus,
    Role,
    RowStatus,
    UploadStatus,
    WeekVersionStatus,
)
from app.core.config import get_settings
from app.core.security import create_access_token, hash_password, verify_password
from app.db.session import get_db
from app.models import (
    AuditLog,
    Department,
    DepartmentAlias,
    ImportBatch,
    ImportRow,
    ImportUploadSession,
    Ticket,
    User,
    WeekVersion,
)
from app.schemas import (
    AuditLogOut,
    DepartmentAliasInput,
    DepartmentCreate,
    DepartmentOut,
    DepartmentPatch,
    ImportBatchOut,
    ImportRowsPatchRequest,
    ImportUploadChunkOut,
    ImportUploadCreate,
    ImportUploadSessionOut,
    LoginRequest,
    UserCreate,
    UserOut,
    UserPatch,
    WeekVersionOut,
)
from app.services.audit import write_audit
from app.services.departments import (
    DepartmentResolver,
    ensure_department_index,
    find_department_by_text,
    normalize_department_alias,
)
from app.services.importer import (
    ImportValidationError,
    ParsedImport,
    make_template_csv,
    make_template_xlsx,
    normalize_area,
    parse_import_file,
)
from app.services.snapshots import persist_snapshot, rebuild_snapshots
from app.services.uploads import (
    cleanup_expired_uploads,
    remove_upload_file,
    upload_file_sha256,
    upload_path,
)
from app.services.week import date_label, week_key_from_date

router = APIRouter(prefix="/api/admin", tags=["admin"])
logger = logging.getLogger(__name__)


def serialize_batch(batch: ImportBatch) -> ImportBatchOut:
    return ImportBatchOut.model_validate(batch)


def serialize_upload_session(
    session: ImportUploadSession, *, resumed: bool
) -> ImportUploadSessionOut:
    return ImportUploadSessionOut(
        id=session.id,
        filename=session.filename,
        file_sha256=session.file_sha256,
        total_size=session.total_size,
        uploaded_size=session.uploaded_size,
        chunk_size=get_settings().upload_chunk_size,
        status=session.status.value,
        resumed=resumed,
        batch_id=session.batch_id,
    )


def _completed_import_stream(batch: ImportBatch) -> StreamingResponse:
    event = {
        "type": "complete",
        "stage": "complete",
        "progress": 100,
        "message": f"文件此前已导入，共 {batch.total_rows} 行",
        "batch": serialize_batch(batch).model_dump(mode="json"),
    }
    return StreamingResponse(
        iter([json.dumps(event, ensure_ascii=False) + "\n"]),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


def _persist_import_batch(
    *,
    db: Session,
    request: Request,
    user: User,
    filename: str,
    parsed: ParsedImport,
    commit: bool = True,
) -> ImportBatch:
    batch = ImportBatch(
        filename=filename,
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
                department_id=row.department_id,
                dept=row.dept,
                area=row.area,
                desc=row.desc,
                department_source=row.department_source,
                department_confidence=row.department_confidence,
                department_reason=row.department_reason,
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
    if commit:
        db.commit()
    else:
        db.flush()
    stored = db.scalar(
        select(ImportBatch)
        .options(selectinload(ImportBatch.rows))
        .where(ImportBatch.id == batch.id)
    )
    if stored is None:
        raise RuntimeError("导入批次写入后无法读取")
    return stored


def _import_stream_response(
    *,
    request: Request,
    db: Session,
    user: User,
    filename: str,
    content: bytes,
    upload_session_id: int | None = None,
) -> StreamingResponse:
    async def event_stream() -> AsyncIterator[str]:
        queue: asyncio.Queue[dict[str, object]] = asyncio.Queue()

        def emit(event: dict[str, object]) -> None:
            queue.put_nowait(event)

        def report_progress(stage: str, current: int, total: int) -> None:
            safe_total = max(total, 1)
            if stage == "parsing":
                progress = 42
                message = f"文件结构解析完成，共识别到 {total} 行"
            elif stage == "resolving":
                progress = 45 + int(((current - 1) / safe_total) * 42)
                message = f"正在识别第 {current}/{total} 行的科室"
            elif stage == "classifying":
                progress = 45 + int(((current - 0.5) / safe_total) * 42)
                message = f"正在分类第 {current}/{total} 行的故障"
            else:
                progress = 45 + int((current / safe_total) * 42)
                message = f"已完成 {current}/{total} 行识别"
            emit(
                {
                    "type": "progress",
                    "stage": "parsing" if stage == "parsing" else "classifying",
                    "progress": min(progress, 87),
                    "message": message,
                    "processed_rows": current,
                    "total_rows": total,
                }
            )

        async def process_import() -> None:
            try:
                emit(
                    {
                        "type": "progress",
                        "stage": "validating",
                        "progress": 38,
                        "message": "正在校验文件格式并加载科室索引",
                    }
                )
                ensure_department_index(db)
                parsed = await parse_import_file(
                    filename=filename,
                    content=content,
                    department_resolver=DepartmentResolver(db),
                    progress_callback=report_progress,
                )
                emit(
                    {
                        "type": "progress",
                        "stage": "saving",
                        "progress": 92,
                        "message": f"正在写入 {len(parsed.rows)} 行导入结果",
                        "processed_rows": len(parsed.rows),
                        "total_rows": len(parsed.rows),
                    }
                )
                batch = _persist_import_batch(
                    db=db,
                    request=request,
                    user=user,
                    filename=filename,
                    parsed=parsed,
                    commit=upload_session_id is None,
                )
                if upload_session_id is not None:
                    upload_session = db.get(ImportUploadSession, upload_session_id)
                    if upload_session is None:
                        raise RuntimeError("上传会话不存在")
                    upload_session.status = UploadStatus.COMPLETED
                    upload_session.batch_id = batch.id
                    db.commit()
                    remove_upload_file(upload_session_id)
                emit(
                    {
                        "type": "complete",
                        "stage": "complete",
                        "progress": 100,
                        "message": f"导入完成，共 {batch.total_rows} 行",
                        "batch": serialize_batch(batch).model_dump(mode="json"),
                    }
                )
            except ImportValidationError as exc:
                db.rollback()
                if upload_session_id is not None:
                    upload_session = db.get(ImportUploadSession, upload_session_id)
                    if upload_session is not None:
                        upload_session.status = UploadStatus.FAILED
                        db.commit()
                    remove_upload_file(upload_session_id)
                emit({"type": "error", "message": str(exc)})
            except Exception:
                db.rollback()
                logger.exception("流式导入失败: %s", filename)
                emit({"type": "error", "message": "导入处理失败，请查看服务日志"})

        task = asyncio.create_task(process_import())
        try:
            while True:
                event = await queue.get()
                yield json.dumps(event, ensure_ascii=False) + "\n"
                if event["type"] in {"complete", "error"}:
                    break
        finally:
            if not task.done():
                task.cancel()
            with suppress(asyncio.CancelledError):
                await task
            if task.cancelled():
                db.rollback()

    return StreamingResponse(
        event_stream(),
        media_type="application/x-ndjson",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )


def _load_department(db: Session, department_id: int) -> Department | None:
    return db.scalar(
        select(Department)
        .options(selectinload(Department.aliases))
        .where(Department.id == department_id)
    )


def _replace_department_aliases(
    db: Session,
    department: Department,
    aliases: list[DepartmentAliasInput],
) -> None:
    requested: dict[str, DepartmentAliasInput] = {}
    canonical = DepartmentAliasInput(alias=department.canonical_name)
    for item in [*aliases, canonical]:
        normalized = normalize_department_alias(item.alias)
        if not normalized:
            raise HTTPException(status_code=422, detail="科室别名不能为空")
        requested[normalized] = DepartmentAliasInput(
            alias=item.alias.strip(),
            area_hint=(item.area_hint or "").strip() or None,
        )

    conflicts = db.scalars(
        select(DepartmentAlias).where(
            DepartmentAlias.normalized_alias.in_(requested),
            DepartmentAlias.department_id != department.id,
        )
    ).all()
    if conflicts:
        raise HTTPException(status_code=409, detail=f"科室别名已存在：{conflicts[0].alias}")

    existing = {alias.normalized_alias: alias for alias in department.aliases}
    for normalized, item in requested.items():
        alias = existing.pop(normalized, None)
        if alias is None:
            department.aliases.append(
                DepartmentAlias(
                    alias=item.alias,
                    normalized_alias=normalized,
                    area_hint=item.area_hint,
                )
            )
        else:
            alias.alias = item.alias
            alias.area_hint = item.area_hint
    for alias in existing.values():
        db.delete(alias)
    db.flush()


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
        secure=settings.session_cookie_secure,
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
    settings = get_settings()
    response.delete_cookie(
        settings.session_cookie_name,
        httponly=True,
        samesite="lax",
        secure=settings.session_cookie_secure,
    )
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


@router.get("/departments", response_model=list[DepartmentOut])
def list_departments(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles(Role.ADMIN, Role.EDITOR, Role.VIEWER)),
) -> list[Department]:
    ensure_department_index(db)
    db.commit()
    return db.scalars(
        select(Department)
        .options(selectinload(Department.aliases))
        .order_by(Department.is_fallback, Department.canonical_name)
    ).all()


@router.post("/departments", response_model=DepartmentOut)
def create_department(
    payload: DepartmentCreate,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.ADMIN)),
) -> Department:
    canonical_name = payload.canonical_name.strip()
    if db.scalar(select(Department).where(Department.canonical_name == canonical_name)):
        raise HTTPException(status_code=409, detail="规范科室名已存在")
    if payload.is_fallback and db.scalar(
        select(Department).where(Department.is_fallback.is_(True))
    ):
        raise HTTPException(status_code=409, detail="只能存在一个未分类科室")

    department = Department(
        canonical_name=canonical_name,
        is_active=payload.is_active,
        is_fallback=payload.is_fallback,
    )
    db.add(department)
    db.flush()
    _replace_department_aliases(db, department, payload.aliases)
    write_audit(
        db,
        actor=user,
        action="department_created",
        entity_type="department",
        entity_id=department.id,
        metadata={"canonicalName": department.canonical_name},
        request=request,
    )
    db.commit()
    return _load_department(db, department.id)


@router.patch("/departments/{department_id}", response_model=DepartmentOut)
def patch_department(
    department_id: int,
    payload: DepartmentPatch,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.ADMIN)),
) -> Department:
    department = _load_department(db, department_id)
    if department is None:
        raise HTTPException(status_code=404, detail="科室不存在")
    if department.is_fallback and payload.is_fallback is False:
        raise HTTPException(status_code=400, detail="不能取消系统未分类科室")
    if department.is_fallback and payload.is_active is False:
        raise HTTPException(status_code=400, detail="不能停用系统未分类科室")
    if (
        department.is_fallback
        and payload.canonical_name is not None
        and payload.canonical_name.strip() != department.canonical_name
    ):
        raise HTTPException(status_code=400, detail="不能重命名系统未分类科室")
    if payload.is_fallback and not department.is_fallback:
        raise HTTPException(status_code=400, detail="不能更换系统未分类科室")

    old_name = department.canonical_name
    if payload.canonical_name is not None:
        canonical_name = payload.canonical_name.strip()
        duplicate = db.scalar(
            select(Department).where(
                Department.canonical_name == canonical_name,
                Department.id != department.id,
            )
        )
        if duplicate:
            raise HTTPException(status_code=409, detail="规范科室名已存在")
        department.canonical_name = canonical_name
    if payload.is_active is not None:
        department.is_active = payload.is_active
    if payload.aliases is not None or department.canonical_name != old_name:
        aliases = payload.aliases
        if aliases is None:
            aliases = [
                DepartmentAliasInput(alias=alias.alias, area_hint=alias.area_hint)
                for alias in department.aliases
            ]
        _replace_department_aliases(db, department, aliases)

    rebuilt = 0
    if department.canonical_name != old_name:
        db.execute(
            update(ImportRow)
            .where(ImportRow.department_id == department.id)
            .values(dept=department.canonical_name)
        )
        db.execute(
            update(Ticket)
            .where(Ticket.department_id == department.id)
            .values(dept=department.canonical_name)
        )
        db.flush()
        rebuilt = rebuild_snapshots(db, department_id=department.id)

    write_audit(
        db,
        actor=user,
        action="department_updated",
        entity_type="department",
        entity_id=department.id,
        metadata={
            "oldName": old_name,
            "canonicalName": department.canonical_name,
            "isActive": department.is_active,
            "rebuiltSnapshots": rebuilt,
        },
        request=request,
    )
    db.commit()
    return _load_department(db, department.id)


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
    ensure_department_index(db)
    try:
        parsed = await parse_import_file(
            filename=file.filename or "upload",
            content=content,
            department_resolver=DepartmentResolver(db),
        )
    except ImportValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return serialize_batch(
        _persist_import_batch(
            db=db,
            request=request,
            user=user,
            filename=file.filename or "upload",
            parsed=parsed,
        )
    )


@router.post("/imports/stream")
async def create_import_stream(
    request: Request,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.ADMIN, Role.EDITOR)),
) -> StreamingResponse:
    content = await file.read()
    return _import_stream_response(
        request=request,
        db=db,
        user=user,
        filename=file.filename or "upload",
        content=content,
    )


@router.post("/import-uploads", response_model=ImportUploadSessionOut)
def create_or_resume_import_upload(
    payload: ImportUploadCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.ADMIN, Role.EDITOR)),
) -> ImportUploadSessionOut:
    settings = get_settings()
    if payload.total_size > settings.max_upload_size:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"文件不能超过 {settings.max_upload_size // 1024 // 1024} MB",
        )

    expired_upload_count = cleanup_expired_uploads(db)
    sessions = db.scalars(
        select(ImportUploadSession)
        .where(
            ImportUploadSession.uploaded_by_id == user.id,
            ImportUploadSession.file_sha256 == payload.file_sha256,
            ImportUploadSession.total_size == payload.total_size,
            ImportUploadSession.status.in_(
                [UploadStatus.UPLOADING, UploadStatus.PROCESSING, UploadStatus.COMPLETED]
            ),
        )
        .order_by(ImportUploadSession.created_at.desc())
    ).all()
    for session in sessions:
        if session.status == UploadStatus.COMPLETED:
            if session.batch_id is not None and db.get(ImportBatch, session.batch_id) is not None:
                if expired_upload_count:
                    db.commit()
                return serialize_upload_session(session, resumed=True)
            continue

        path = upload_path(session.id)
        disk_size = path.stat().st_size if path.exists() else 0
        if disk_size > session.total_size:
            session.status = UploadStatus.FAILED
            remove_upload_file(session.id)
            continue
        session.filename = payload.filename
        session.uploaded_size = disk_size
        session.status = UploadStatus.UPLOADING
        db.commit()
        return serialize_upload_session(session, resumed=disk_size > 0)

    session = ImportUploadSession(
        filename=payload.filename,
        file_sha256=payload.file_sha256,
        total_size=payload.total_size,
        uploaded_size=0,
        status=UploadStatus.UPLOADING,
        uploaded_by_id=user.id,
    )
    db.add(session)
    db.flush()
    upload_path(session.id).touch(exist_ok=True)
    db.commit()
    db.refresh(session)
    return serialize_upload_session(session, resumed=False)


@router.put("/import-uploads/{upload_id}/chunk", response_model=ImportUploadChunkOut)
async def append_import_upload_chunk(
    upload_id: int,
    request: Request,
    upload_offset: int = Header(alias="Upload-Offset", ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.ADMIN, Role.EDITOR)),
) -> ImportUploadChunkOut:
    settings = get_settings()
    session = db.scalar(
        select(ImportUploadSession)
        .where(
            ImportUploadSession.id == upload_id,
            ImportUploadSession.uploaded_by_id == user.id,
        )
        .with_for_update()
    )
    if session is None:
        raise HTTPException(status_code=404, detail="上传会话不存在")
    if session.status != UploadStatus.UPLOADING:
        raise HTTPException(status_code=409, detail="上传会话当前不能接收分片")

    path = upload_path(session.id)
    disk_size = path.stat().st_size if path.exists() else 0
    if disk_size > session.total_size:
        session.status = UploadStatus.FAILED
        db.commit()
        remove_upload_file(session.id)
        raise HTTPException(status_code=409, detail="服务端临时文件大小异常，请重新上传")
    if session.uploaded_size != disk_size:
        session.uploaded_size = disk_size
    if upload_offset != session.uploaded_size:
        db.commit()
        raise HTTPException(
            status_code=409,
            detail={
                "message": "上传偏移不一致",
                "expected_offset": session.uploaded_size,
            },
        )

    chunk = await request.body()
    if not chunk:
        raise HTTPException(status_code=400, detail="上传分片不能为空")
    if len(chunk) > settings.upload_chunk_size:
        raise HTTPException(status_code=413, detail="上传分片超过允许大小")
    if session.uploaded_size + len(chunk) > session.total_size:
        raise HTTPException(status_code=400, detail="上传内容超过文件声明大小")

    with path.open("ab") as handle:
        handle.write(chunk)
        handle.flush()
        os.fsync(handle.fileno())
    session.uploaded_size += len(chunk)
    db.commit()
    return ImportUploadChunkOut(
        id=session.id,
        uploaded_size=session.uploaded_size,
        total_size=session.total_size,
        complete=session.uploaded_size == session.total_size,
    )


@router.post("/import-uploads/{upload_id}/complete")
def complete_import_upload(
    upload_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.ADMIN, Role.EDITOR)),
) -> StreamingResponse:
    session = db.scalar(
        select(ImportUploadSession)
        .where(
            ImportUploadSession.id == upload_id,
            ImportUploadSession.uploaded_by_id == user.id,
        )
        .with_for_update()
    )
    if session is None:
        raise HTTPException(status_code=404, detail="上传会话不存在")
    if session.status == UploadStatus.COMPLETED and session.batch_id is not None:
        batch = db.scalar(
            select(ImportBatch)
            .options(selectinload(ImportBatch.rows))
            .where(ImportBatch.id == session.batch_id)
        )
        if batch is not None:
            db.rollback()
            return _completed_import_stream(batch)
    if session.status != UploadStatus.UPLOADING:
        raise HTTPException(status_code=409, detail="上传会话当前不能完成导入")

    path = upload_path(session.id)
    disk_size = path.stat().st_size if path.exists() else 0
    if session.uploaded_size != session.total_size or disk_size != session.total_size:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "文件尚未上传完成",
                "expected_offset": disk_size,
            },
        )
    if upload_file_sha256(session.id) != session.file_sha256:
        session.status = UploadStatus.FAILED
        db.commit()
        remove_upload_file(session.id)
        raise HTTPException(status_code=400, detail="文件校验失败，请重新选择原文件上传")

    content = path.read_bytes()
    session.status = UploadStatus.PROCESSING
    db.flush()
    return _import_stream_response(
        request=request,
        db=db,
        user=user,
        filename=session.filename,
        content=content,
        upload_session_id=session.id,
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


@router.delete("/imports/{batch_id}")
def delete_import(
    batch_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles(Role.ADMIN, Role.EDITOR)),
) -> dict[str, bool]:
    batch = db.scalar(
        select(ImportBatch).where(ImportBatch.id == batch_id).with_for_update()
    )
    if not batch:
        raise HTTPException(status_code=404, detail="导入批次不存在")
    if batch.status != ImportStatus.DRAFT:
        raise HTTPException(status_code=409, detail="只能删除 draft 状态的导入批次")

    write_audit(
        db,
        actor=user,
        action="import_deleted",
        entity_type="import_batch",
        entity_id=batch.id,
        metadata={
            "filename": batch.filename,
            "weekKey": batch.week_key,
            "rows": batch.total_rows,
        },
        request=request,
    )
    db.delete(batch)
    db.commit()
    return {"ok": True}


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
        selected_department = None
        if patch.department_id is not None:
            selected_department = db.get(Department, patch.department_id)
            if selected_department is None:
                raise HTTPException(status_code=404, detail=f"科室不存在：{patch.department_id}")
            if not selected_department.is_active:
                raise HTTPException(status_code=400, detail=f"科室已停用：{selected_department.canonical_name}")
        elif patch.dept is not None:
            selected_department = find_department_by_text(db, patch.dept)
            if selected_department is None:
                raise HTTPException(status_code=400, detail=f"科室不在有效索引中：{patch.dept}")
        if selected_department is not None:
            row.department_id = selected_department.id
            row.dept = selected_department.canonical_name
            row.department_source = DepartmentSource.MANUAL
            row.department_confidence = 1.0
            row.department_reason = "人工确认"
        if patch.area is not None:
            row.area = normalize_area(patch.area)
        if patch.desc is not None:
            row.desc = patch.desc.strip()
        if patch.final_category is not None:
            row.final_category = patch.final_category

        errors: list[str] = []
        review_errors: list[str] = []
        if row.ticket_date is None:
            errors.append("日期必须为 YYYY-MM-DD")
        if row.week_key != batch.week_key:
            errors.append("修正后的日期不能跨周")
        if not row.department_id or not row.dept:
            errors.append("科室不能为空")
        elif row.department_source == DepartmentSource.FALLBACK:
            review_errors.append("科室识别需要人工确认")
        if not row.desc:
            errors.append("问题描述不能为空")
        if not row.final_category:
            errors.append("分类不能为空")
        row.validation_errors = [*errors, *review_errors]
        if errors:
            row.validation_status = RowStatus.INVALID
        elif review_errors:
            row.validation_status = RowStatus.NEEDS_REVIEW
        else:
            row.validation_status = RowStatus.VALID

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
        if row.validation_status != RowStatus.VALID
        or not row.final_category
        or not row.department_id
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
                department_id=row.department_id,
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
