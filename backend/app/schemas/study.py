from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _normalize_aware_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Timestamp must include timezone information")
    return value.astimezone(timezone.utc)

PlanType = Literal["daily", "weekly", "revision"]
PlanStatus = Literal["planned", "in_progress", "completed", "skipped"]


class StudyPlanCreate(BaseModel):
    subject_id: int | None = None
    topic_id: int | None = None
    title: str = Field(min_length=1, max_length=200)
    scheduled_date: date
    planned_minutes: int = Field(gt=0, le=1440)
    plan_type: PlanType = "daily"
    status: PlanStatus = "planned"
    notes: str | None = None


class StudyPlanUpdate(BaseModel):
    subject_id: int | None = None
    topic_id: int | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)
    scheduled_date: date | None = None
    planned_minutes: int | None = Field(default=None, gt=0, le=1440)
    plan_type: PlanType | None = None
    status: PlanStatus | None = None
    notes: str | None = None


class StudyPlanResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subject_id: int | None
    topic_id: int | None
    title: str
    scheduled_date: date
    planned_minutes: int
    plan_type: PlanType
    status: PlanStatus
    notes: str | None
    created_at: datetime
    updated_at: datetime


class StudySessionCreate(BaseModel):
    subject_id: int | None = None
    topic_id: int | None = None
    study_plan_id: int | None = None
    started_at: datetime
    ended_at: datetime | None = None
    duration_minutes: int = Field(gt=0, le=1440)
    focus_rating: int | None = Field(default=None, ge=1, le=5)
    notes: str | None = None

    @field_validator("started_at", "ended_at")
    @classmethod
    def validate_session_timestamps(cls, value: datetime | None) -> datetime | None:
        return _normalize_aware_utc(value)


class StudySessionUpdate(BaseModel):
    subject_id: int | None = None
    topic_id: int | None = None
    started_at: datetime | None = None
    ended_at: datetime | None = None
    duration_minutes: int | None = Field(default=None, gt=0, le=1440)
    focus_rating: int | None = Field(default=None, ge=1, le=5)
    notes: str | None = None

    @field_validator("started_at", "ended_at")
    @classmethod
    def validate_session_timestamps(cls, value: datetime | None) -> datetime | None:
        return _normalize_aware_utc(value)


class StudySessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subject_id: int | None
    topic_id: int | None
    study_plan_id: int | None
    started_at: datetime
    ended_at: datetime | None
    duration_minutes: int
    focus_rating: int | None
    notes: str | None
    created_at: datetime
    updated_at: datetime


class WeakTopicItem(BaseModel):
    topic_id: int
    subject_id: int
    subject_name: str
    title: str
    status: str
    confidence_level: int | None
    last_studied_at: datetime | None
    reason: str


class StudyAnalyticsResponse(BaseModel):
    total_study_minutes: int
    total_study_hours: Decimal
    last_7_days_minutes: int
    last_7_days_hours: Decimal
    total_topics: int
    completed_topics: int
    topic_completion_percentage: Decimal
    planned_tasks: int
    completed_tasks: int
    pending_tasks: int
    average_focus_rating: Decimal | None
