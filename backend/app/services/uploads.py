import hashlib
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.constants import UploadStatus
from app.core.config import get_settings
from app.models import ImportUploadSession


def upload_path(session_id: int) -> Path:
    root = Path(get_settings().upload_dir)
    root.mkdir(parents=True, exist_ok=True)
    return root / f"{session_id}.part"


def remove_upload_file(session_id: int) -> None:
    upload_path(session_id).unlink(missing_ok=True)


def upload_file_sha256(session_id: int) -> str:
    digest = hashlib.sha256()
    with upload_path(session_id).open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def cleanup_expired_uploads(db: Session) -> int:
    settings = get_settings()
    cutoff = datetime.now(UTC) - timedelta(hours=settings.upload_session_ttl_hours)
    sessions = db.scalars(
        select(ImportUploadSession).where(
            ImportUploadSession.status.in_(
                [UploadStatus.UPLOADING, UploadStatus.PROCESSING, UploadStatus.FAILED]
            ),
            ImportUploadSession.updated_at < cutoff,
        )
    ).all()
    for session in sessions:
        remove_upload_file(session.id)
        db.delete(session)
    if sessions:
        db.flush()
    return len(sessions)
