import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.storage import get_storage_backend
from app.models.knowledge import Note, Resource
from app.schemas.knowledge import (
    KnowledgeSearchResponse,
    NoteCreate,
    NoteUpdate,
    ResourceLinkCreate,
)
from app.services.academic_service import ensure_owned_subject

ALLOWED_EXTENSIONS = {".pdf", ".txt", ".md", ".doc", ".docx", ".png", ".jpg", ".jpeg", ".csv"}
ALLOWED_MIME_TYPES = {
    "application/pdf",
    "text/plain",
    "text/markdown",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "image/png",
    "image/jpeg",
    "text/csv",
    "application/octet-stream",
}


def _upload_root() -> Path:
    root = Path(settings.UPLOAD_DIR).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _safe_file_path(stored_filename: str) -> Path:
    root = _upload_root()
    candidate = (root / stored_filename).resolve()
    if not candidate.is_relative_to(root):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid file path")
    return candidate


def _ensure_owned_note(db: Session, user_id: int, note_id: int) -> Note:
    note = db.scalar(select(Note).where(Note.id == note_id, Note.user_id == user_id))
    if note is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Note not found")
    return note


def _ensure_owned_resource(db: Session, user_id: int, resource_id: int) -> Resource:
    res = db.scalar(
        select(Resource).where(Resource.id == resource_id, Resource.user_id == user_id)
    )
    if res is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resource not found")
    return res


# ---------------------------------------------------------------------------
# Notes
# ---------------------------------------------------------------------------


def create_note(db: Session, user_id: int, payload: NoteCreate) -> Note:
    if payload.subject_id is not None:
        ensure_owned_subject(db, user_id, payload.subject_id)
    note = Note(user_id=user_id, **payload.model_dump())
    db.add(note)
    db.commit()
    db.refresh(note)
    return note


def list_notes(
    db: Session,
    user_id: int,
    *,
    subject_id: int | None = None,
    tag: str | None = None,
    query: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[Note]:
    stmt = select(Note).where(Note.user_id == user_id)
    if subject_id is not None:
        stmt = stmt.where(Note.subject_id == subject_id)
    if tag:
        stmt = stmt.where(Note.tags.ilike(f"%{tag.strip()}%"))
    if query:
        pattern = f"%{query.strip()}%"
        stmt = stmt.where(
            or_(
                Note.title.ilike(pattern),
                Note.content.ilike(pattern),
                Note.tags.ilike(pattern),
            )
        )
    return list(
        db.scalars(
            stmt.order_by(Note.is_pinned.desc(), Note.updated_at.desc(), Note.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )


def get_note(db: Session, user_id: int, note_id: int) -> Note:
    return _ensure_owned_note(db, user_id, note_id)


def update_note(db: Session, user_id: int, note_id: int, payload: NoteUpdate) -> Note:
    note = _ensure_owned_note(db, user_id, note_id)
    updates = payload.model_dump(exclude_unset=True)
    if updates.get("subject_id") is not None:
        ensure_owned_subject(db, user_id, updates["subject_id"])
    for field, value in updates.items():
        setattr(note, field, value)
    db.commit()
    db.refresh(note)
    return note


def delete_note(db: Session, user_id: int, note_id: int) -> None:
    note = _ensure_owned_note(db, user_id, note_id)
    db.delete(note)
    db.commit()


# ---------------------------------------------------------------------------
# Resources (Local disk MVP with UUID filenames)
# ---------------------------------------------------------------------------


def create_resource_link(
    db: Session, user_id: int, payload: ResourceLinkCreate
) -> Resource:
    url = payload.external_url.strip()
    if not (url.startswith("http://") or url.startswith("https://")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="External URL must start with http:// or https://",
        )
    if payload.subject_id is not None:
        ensure_owned_subject(db, user_id, payload.subject_id)
    res = Resource(
        user_id=user_id,
        subject_id=payload.subject_id,
        title=payload.title,
        description=payload.description,
        resource_type="link",
        external_url=url,
    )
    db.add(res)
    db.commit()
    db.refresh(res)
    return res


async def upload_resource_file(
    db: Session,
    user_id: int,
    *,
    file: UploadFile,
    title: str,
    subject_id: int | None = None,
    description: str | None = None,
) -> Resource:
    if subject_id is not None:
        ensure_owned_subject(db, user_id, subject_id)

    original_name = Path(file.filename or "").name
    ext = Path(original_name).suffix.lower()
    if not original_name or ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    mime_type = (file.content_type or "application/octet-stream").lower()
    if mime_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported MIME type",
        )

    content = await file.read(settings.MAX_UPLOAD_SIZE_BYTES + 1)
    if len(content) > settings.MAX_UPLOAD_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="File exceeds maximum allowed upload size",
        )

    stored_name = f"{uuid.uuid4().hex}{ext}"
    if settings.STORAGE_BACKEND == "r2":
        prefix = settings.R2_KEY_PREFIX.strip().strip("/") or "knowledge"
        storage_key = f"{prefix}/{user_id}/{stored_name}"
    else:
        storage_key = stored_name

    storage = get_storage_backend()
    storage.put(storage_key, content, mime_type)

    res = Resource(
        user_id=user_id,
        subject_id=subject_id,
        title=title.strip() or original_name,
        description=description,
        resource_type="file",
        original_filename=original_name,
        stored_filename=storage_key,
        mime_type=mime_type,
        file_size_bytes=len(content),
    )
    try:
        db.add(res)
        db.commit()
        db.refresh(res)
        return res
    except Exception:
        db.rollback()
        storage.delete(storage_key)
        raise


def list_resources(
    db: Session,
    user_id: int,
    *,
    subject_id: int | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[Resource]:
    stmt = select(Resource).where(Resource.user_id == user_id)
    if subject_id is not None:
        stmt = stmt.where(Resource.subject_id == subject_id)
    return list(
        db.scalars(
            stmt.order_by(Resource.created_at.desc(), Resource.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )


def get_resource_file(
    db: Session, user_id: int, resource_id: int
) -> tuple[Resource, Path]:
    res = _ensure_owned_resource(db, user_id, resource_id)
    if res.resource_type != "file" or not res.stored_filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Resource is not a downloadable file",
        )
    path = _safe_file_path(res.stored_filename)
    if not path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Stored file not found"
        )
    return res, path


def get_resource_content(
    db: Session, user_id: int, resource_id: int
) -> tuple[Resource, bytes]:
    res = _ensure_owned_resource(db, user_id, resource_id)
    if res.resource_type != "file" or not res.stored_filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Resource is not a downloadable file",
        )
    content = get_storage_backend().get(res.stored_filename)
    return res, content


def delete_resource(db: Session, user_id: int, resource_id: int) -> None:
    res = _ensure_owned_resource(db, user_id, resource_id)
    stored = res.stored_filename
    db.delete(res)
    db.commit()
    if stored:
        get_storage_backend().delete(stored)


def search_knowledge(
    db: Session, user_id: int, query: str, *, limit: int = 50
) -> KnowledgeSearchResponse:
    pattern = f"%{query.strip()}%"
    notes = list(
        db.scalars(
            select(Note)
            .where(
                Note.user_id == user_id,
                or_(
                    Note.title.ilike(pattern),
                    Note.content.ilike(pattern),
                    Note.tags.ilike(pattern),
                ),
            )
            .order_by(Note.updated_at.desc())
            .limit(limit)
        ).all()
    )
    resources = list(
        db.scalars(
            select(Resource)
            .where(
                Resource.user_id == user_id,
                or_(
                    Resource.title.ilike(pattern),
                    Resource.description.ilike(pattern),
                    Resource.original_filename.ilike(pattern),
                ),
            )
            .order_by(Resource.created_at.desc())
            .limit(limit)
        ).all()
    )
    return KnowledgeSearchResponse(notes=notes, resources=resources)
