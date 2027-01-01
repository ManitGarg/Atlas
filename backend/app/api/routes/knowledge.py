from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.dependencies import get_db
from app.models.user import User
from app.schemas.knowledge import (
    KnowledgeSearchResponse,
    NoteCreate,
    NoteResponse,
    NoteUpdate,
    ResourceLinkCreate,
    ResourceResponse,
)
from app.services import knowledge_service

router = APIRouter(prefix="/knowledge", tags=["Knowledge"])


# Notes
@router.post("/notes", response_model=NoteResponse, status_code=status.HTTP_201_CREATED)
def create_note(
    payload: NoteCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return knowledge_service.create_note(db, current_user.id, payload)


@router.get("/notes", response_model=list[NoteResponse])
def list_notes(
    subject_id: int | None = None,
    tag: str | None = None,
    q: str | None = None,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return knowledge_service.list_notes(
        db,
        current_user.id,
        subject_id=subject_id,
        tag=tag,
        query=q,
        limit=limit,
        offset=offset,
    )


@router.get("/notes/{note_id}", response_model=NoteResponse)
def get_note(
    note_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return knowledge_service.get_note(db, current_user.id, note_id)


@router.put("/notes/{note_id}", response_model=NoteResponse)
def update_note(
    note_id: int,
    payload: NoteUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return knowledge_service.update_note(db, current_user.id, note_id, payload)


@router.delete("/notes/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_note(
    note_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    knowledge_service.delete_note(db, current_user.id, note_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# Resources
@router.post(
    "/resources/links",
    response_model=ResourceResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_resource_link(
    payload: ResourceLinkCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return knowledge_service.create_resource_link(db, current_user.id, payload)


@router.post(
    "/resources/upload",
    response_model=ResourceResponse,
    status_code=status.HTTP_201_CREATED,
)
async def upload_resource(
    file: UploadFile = File(...),
    title: str = Form(..., min_length=1, max_length=200),
    subject_id: int | None = Form(default=None),
    description: str | None = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return await knowledge_service.upload_resource_file(
        db,
        current_user.id,
        file=file,
        title=title,
        subject_id=subject_id,
        description=description,
    )


@router.get("/resources", response_model=list[ResourceResponse])
def list_resources(
    subject_id: int | None = None,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return knowledge_service.list_resources(
        db, current_user.id, subject_id=subject_id, limit=limit, offset=offset
    )


@router.get("/resources/{resource_id}/download")
def download_resource(
    resource_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    res, content = knowledge_service.get_resource_content(db, current_user.id, resource_id)
    safe_name = (res.original_filename or "download").replace('"', "").replace("\r", "").replace("\n", "")
    return Response(
        content=content,
        media_type=res.mime_type or "application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )


@router.delete("/resources/{resource_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_resource(
    resource_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    knowledge_service.delete_resource(db, current_user.id, resource_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# Unified Search
@router.get("/search", response_model=KnowledgeSearchResponse)
def search_knowledge(
    q: str = Query(..., min_length=1, max_length=200),
    limit: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return knowledge_service.search_knowledge(db, current_user.id, q, limit=limit)
