from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ResourceType = Literal["file", "link"]


class NoteCreate(BaseModel):
    subject_id: int | None = None
    title: str = Field(min_length=1, max_length=200)
    content: str = ""
    tags: str | None = Field(default=None, max_length=500)
    is_pinned: bool = False


class NoteUpdate(BaseModel):
    subject_id: int | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)
    content: str | None = None
    tags: str | None = Field(default=None, max_length=500)
    is_pinned: bool | None = None


class NoteResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subject_id: int | None
    title: str
    content: str
    tags: str | None
    is_pinned: bool
    created_at: datetime
    updated_at: datetime


class ResourceLinkCreate(BaseModel):
    subject_id: int | None = None
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    external_url: str = Field(min_length=1, max_length=2000)


class ResourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subject_id: int | None
    title: str
    description: str | None
    resource_type: ResourceType
    original_filename: str | None
    mime_type: str | None
    file_size_bytes: int | None
    external_url: str | None
    created_at: datetime
    updated_at: datetime


class KnowledgeSearchResponse(BaseModel):
    notes: list[NoteResponse]
    resources: list[ResourceResponse]
