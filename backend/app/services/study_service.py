from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models.academic import Subject, Topic
from app.models.study import StudyPlan, StudySession
from app.schemas.study import (
    StudyAnalyticsResponse,
    StudyPlanCreate,
    StudyPlanUpdate,
    StudySessionCreate,
    StudySessionUpdate,
    WeakTopicItem,
)
from app.services.academic_service import ensure_owned_subject, ensure_owned_topic

_ZERO = Decimal("0.00")


def _q2(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _ensure_owned_plan(db: Session, user_id: int, plan_id: int) -> StudyPlan:
    plan = db.scalar(
        select(StudyPlan).where(StudyPlan.id == plan_id, StudyPlan.user_id == user_id)
    )
    if plan is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Study plan not found"
        )
    return plan


def _ensure_owned_session(db: Session, user_id: int, session_id: int) -> StudySession:
    session = db.scalar(
        select(StudySession).where(
            StudySession.id == session_id, StudySession.user_id == user_id
        )
    )
    if session is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Study session not found"
        )
    return session


# ---------------------------------------------------------------------------
# Study Plans
# ---------------------------------------------------------------------------


def create_plan(db: Session, user_id: int, payload: StudyPlanCreate) -> StudyPlan:
    if payload.subject_id is not None:
        ensure_owned_subject(db, user_id, payload.subject_id)
    if payload.topic_id is not None:
        ensure_owned_topic(db, user_id, payload.topic_id)
    plan = StudyPlan(user_id=user_id, **payload.model_dump())
    db.add(plan)
    db.commit()
    db.refresh(plan)
    return plan


def list_plans(
    db: Session,
    user_id: int,
    *,
    date_from: date | None = None,
    date_to: date | None = None,
    plan_type: str | None = None,
    status_filter: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[StudyPlan]:
    stmt = select(StudyPlan).where(StudyPlan.user_id == user_id)
    if date_from is not None:
        stmt = stmt.where(StudyPlan.scheduled_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(StudyPlan.scheduled_date <= date_to)
    if plan_type is not None:
        stmt = stmt.where(StudyPlan.plan_type == plan_type)
    if status_filter is not None:
        stmt = stmt.where(StudyPlan.status == status_filter)
    return list(
        db.scalars(
            stmt.order_by(StudyPlan.scheduled_date.asc(), StudyPlan.id)
            .limit(limit)
            .offset(offset)
        ).all()
    )


def update_plan(
    db: Session, user_id: int, plan_id: int, payload: StudyPlanUpdate
) -> StudyPlan:
    plan = _ensure_owned_plan(db, user_id, plan_id)
    updates = payload.model_dump(exclude_unset=True)
    if updates.get("subject_id") is not None:
        ensure_owned_subject(db, user_id, updates["subject_id"])
    if updates.get("topic_id") is not None:
        ensure_owned_topic(db, user_id, updates["topic_id"])
    for field, value in updates.items():
        setattr(plan, field, value)
    db.commit()
    db.refresh(plan)
    return plan


def delete_plan(db: Session, user_id: int, plan_id: int) -> None:
    plan = _ensure_owned_plan(db, user_id, plan_id)
    db.delete(plan)
    db.commit()


# ---------------------------------------------------------------------------
# Study Sessions
# ---------------------------------------------------------------------------


def create_session(
    db: Session, user_id: int, payload: StudySessionCreate
) -> StudySession:
    if payload.subject_id is not None:
        ensure_owned_subject(db, user_id, payload.subject_id)
    topic = None
    if payload.topic_id is not None:
        topic = ensure_owned_topic(db, user_id, payload.topic_id)
    if payload.study_plan_id is not None:
        _ensure_owned_plan(db, user_id, payload.study_plan_id)
    if payload.ended_at is not None and payload.ended_at < payload.started_at:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="ended_at must be greater than or equal to started_at",
        )

    session = StudySession(user_id=user_id, **payload.model_dump())
    db.add(session)
    if topic is not None:
        ts = payload.ended_at or payload.started_at
        if topic.last_studied_at is None or ts > topic.last_studied_at:
            topic.last_studied_at = ts
    db.commit()
    db.refresh(session)
    return session


def list_sessions(
    db: Session,
    user_id: int,
    *,
    subject_id: int | None = None,
    topic_id: int | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[StudySession]:
    stmt = select(StudySession).where(StudySession.user_id == user_id)
    if subject_id is not None:
        stmt = stmt.where(StudySession.subject_id == subject_id)
    if topic_id is not None:
        stmt = stmt.where(StudySession.topic_id == topic_id)
    return list(
        db.scalars(
            stmt.order_by(StudySession.started_at.desc(), StudySession.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )


def update_session(
    db: Session, user_id: int, session_id: int, payload: StudySessionUpdate
) -> StudySession:
    session = _ensure_owned_session(db, user_id, session_id)
    updates = payload.model_dump(exclude_unset=True)
    if updates.get("subject_id") is not None:
        ensure_owned_subject(db, user_id, updates["subject_id"])
    topic = None
    if updates.get("topic_id") is not None:
        topic = ensure_owned_topic(db, user_id, updates["topic_id"])

    new_started = updates.get("started_at", session.started_at)
    new_ended = updates.get("ended_at", session.ended_at)
    if new_ended is not None and new_started is not None and new_ended < new_started:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="ended_at must be greater than or equal to started_at",
        )
    for field, value in updates.items():
        setattr(session, field, value)
    if topic is not None:
        ts = new_ended or new_started
        if ts is not None and (topic.last_studied_at is None or ts > topic.last_studied_at):
            topic.last_studied_at = ts
    db.commit()
    db.refresh(session)
    return session


def delete_session(db: Session, user_id: int, session_id: int) -> None:
    session = _ensure_owned_session(db, user_id, session_id)
    db.delete(session)
    db.commit()


# ---------------------------------------------------------------------------
# Weak Topics, Revision Suggestions & Analytics
# ---------------------------------------------------------------------------


def get_weak_topics(db: Session, user_id: int) -> list[WeakTopicItem]:
    rows = db.execute(
        select(Topic, Subject.name)
        .join(Subject, Subject.id == Topic.subject_id)
        .where(
            Topic.user_id == user_id,
            or_(
                Topic.status == "needs_revision",
                Topic.confidence_level <= 2,
                (Topic.status != "completed") & Topic.confidence_level.is_(None),
            ),
        )
        .order_by(Topic.confidence_level.asc().nullsfirst(), Topic.id)
    ).all()

    items: list[WeakTopicItem] = []
    for topic, subject_name in rows:
        if topic.status == "needs_revision":
            reason = "Marked as needs revision"
        elif topic.confidence_level is not None and topic.confidence_level <= 2:
            reason = f"Low confidence ({topic.confidence_level}/5)"
        else:
            reason = "Incomplete with no confidence rating yet"
        items.append(
            WeakTopicItem(
                topic_id=topic.id,
                subject_id=topic.subject_id,
                subject_name=subject_name,
                title=topic.title,
                status=topic.status,
                confidence_level=topic.confidence_level,
                last_studied_at=topic.last_studied_at,
                reason=reason,
            )
        )
    return items


def get_revision_suggestions(
    db: Session, user_id: int, *, stale_days: int = 7
) -> list[WeakTopicItem]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=stale_days)
    rows = db.execute(
        select(Topic, Subject.name)
        .join(Subject, Subject.id == Topic.subject_id)
        .where(
            Topic.user_id == user_id,
            or_(
                Topic.status == "needs_revision",
                Topic.confidence_level <= 2,
                Topic.last_studied_at.is_(None),
                Topic.last_studied_at < cutoff,
            ),
        )
        .order_by(
            Topic.last_studied_at.asc().nullsfirst(),
            Topic.confidence_level.asc().nullsfirst(),
        )
        .limit(20)
    ).all()

    suggestions: list[WeakTopicItem] = []
    for topic, subject_name in rows:
        if topic.status == "needs_revision":
            reason = "Flagged for revision"
        elif topic.confidence_level is not None and topic.confidence_level <= 2:
            reason = f"Low confidence ({topic.confidence_level}/5)"
        elif topic.last_studied_at is None:
            reason = "Never studied yet"
        else:
            reason = f"Not studied in over {stale_days} days"
        suggestions.append(
            WeakTopicItem(
                topic_id=topic.id,
                subject_id=topic.subject_id,
                subject_name=subject_name,
                title=topic.title,
                status=topic.status,
                confidence_level=topic.confidence_level,
                last_studied_at=topic.last_studied_at,
                reason=reason,
            )
        )
    return suggestions


def get_study_analytics(db: Session, user_id: int) -> StudyAnalyticsResponse:
    seven_days_ago = datetime.now(timezone.utc) - timedelta(days=7)
    total_min, last_7_min, avg_focus = db.execute(
        select(
            func.coalesce(func.sum(StudySession.duration_minutes), 0),
            func.coalesce(
                func.sum(StudySession.duration_minutes).filter(
                    StudySession.started_at >= seven_days_ago
                ),
                0,
            ),
            func.avg(StudySession.focus_rating),
        ).where(StudySession.user_id == user_id)
    ).one()

    total_topics, completed_topics = db.execute(
        select(
            func.count(Topic.id),
            func.count(Topic.id).filter(Topic.status == "completed"),
        ).where(Topic.user_id == user_id)
    ).one()

    planned_tasks, completed_tasks, pending_tasks = db.execute(
        select(
            func.count(StudyPlan.id),
            func.count(StudyPlan.id).filter(StudyPlan.status == "completed"),
            func.count(StudyPlan.id).filter(
                StudyPlan.status.in_(("planned", "in_progress"))
            ),
        ).where(StudyPlan.user_id == user_id)
    ).one()

    completion_pct = (
        _q2((Decimal(completed_topics) / Decimal(total_topics)) * Decimal("100"))
        if total_topics > 0
        else _ZERO
    )

    return StudyAnalyticsResponse(
        total_study_minutes=int(total_min),
        total_study_hours=_q2(Decimal(total_min) / Decimal("60")),
        last_7_days_minutes=int(last_7_min),
        last_7_days_hours=_q2(Decimal(last_7_min) / Decimal("60")),
        total_topics=int(total_topics),
        completed_topics=int(completed_topics),
        topic_completion_percentage=completion_pct,
        planned_tasks=int(planned_tasks),
        completed_tasks=int(completed_tasks),
        pending_tasks=int(pending_tasks),
        average_focus_rating=(
            _q2(Decimal(str(avg_focus))) if avg_focus is not None else None
        ),
    )
