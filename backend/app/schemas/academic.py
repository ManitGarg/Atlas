from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

TopicStatus = Literal["not_started", "in_progress", "completed", "needs_revision"]
AssignmentStatus = Literal["pending", "in_progress", "completed", "overdue"]
AssignmentPriority = Literal["low", "medium", "high"]
AttendanceStatus = Literal["present", "absent", "excused"]


class SubjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    code: str | None = Field(default=None, max_length=32)
    color: str | None = Field(default=None, max_length=32)
    instructor: str | None = Field(default=None, max_length=120)
    semester: str | None = Field(default=None, max_length=64)
    credits: Decimal | None = Field(default=None, gt=Decimal("0"), max_digits=4, decimal_places=1)


class SubjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    code: str | None = Field(default=None, max_length=32)
    color: str | None = Field(default=None, max_length=32)
    instructor: str | None = Field(default=None, max_length=120)
    semester: str | None = Field(default=None, max_length=64)
    credits: Decimal | None = Field(default=None, gt=Decimal("0"), max_digits=4, decimal_places=1)


class SubjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str | None
    color: str | None
    instructor: str | None
    semester: str | None
    credits: Decimal | None
    created_at: datetime
    updated_at: datetime


class TopicCreate(BaseModel):
    subject_id: int
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    order_index: int = Field(default=0, ge=0)
    status: TopicStatus = "not_started"
    confidence_level: int | None = Field(default=None, ge=1, le=5)


class TopicUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    order_index: int | None = Field(default=None, ge=0)
    status: TopicStatus | None = None
    confidence_level: int | None = Field(default=None, ge=1, le=5)


class TopicResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subject_id: int
    title: str
    description: str | None
    order_index: int
    status: TopicStatus
    confidence_level: int | None
    completed_at: datetime | None
    last_studied_at: datetime | None
    created_at: datetime
    updated_at: datetime


class AssignmentCreate(BaseModel):
    subject_id: int | None = None
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    due_date: datetime | None = None
    status: AssignmentStatus = "pending"
    priority: AssignmentPriority = "medium"


class AssignmentUpdate(BaseModel):
    subject_id: int | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    due_date: datetime | None = None
    status: AssignmentStatus | None = None
    priority: AssignmentPriority | None = None


class AssignmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subject_id: int | None
    title: str
    description: str | None
    due_date: datetime | None
    status: AssignmentStatus
    priority: AssignmentPriority
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ExamCreate(BaseModel):
    subject_id: int | None = None
    title: str = Field(min_length=1, max_length=200)
    exam_date: datetime
    location: str | None = Field(default=None, max_length=200)
    syllabus_notes: str | None = None


class ExamUpdate(BaseModel):
    subject_id: int | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)
    exam_date: datetime | None = None
    location: str | None = Field(default=None, max_length=200)
    syllabus_notes: str | None = None


class ExamResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subject_id: int | None
    title: str
    exam_date: datetime
    location: str | None
    syllabus_notes: str | None
    created_at: datetime
    updated_at: datetime


class AttendanceCreate(BaseModel):
    subject_id: int
    attendance_date: date
    status: AttendanceStatus
    notes: str | None = None


class AttendanceUpdate(BaseModel):
    status: AttendanceStatus | None = None
    notes: str | None = None


class AttendanceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subject_id: int
    attendance_date: date
    status: AttendanceStatus
    notes: str | None
    created_at: datetime
    updated_at: datetime


class AttendanceSubjectSummary(BaseModel):
    subject_id: int
    subject_name: str
    present: int
    absent: int
    excused: int
    total_counted: int
    attendance_percentage: Decimal
