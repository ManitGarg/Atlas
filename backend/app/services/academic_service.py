from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.academic import Assignment, AttendanceRecord, Exam, Subject, Topic
from app.schemas.academic import (
    AssignmentCreate,
    AssignmentUpdate,
    AttendanceCreate,
    AttendanceSubjectSummary,
    AttendanceUpdate,
    ExamCreate,
    ExamUpdate,
    SubjectCreate,
    SubjectUpdate,
    TopicCreate,
    TopicUpdate,
)

_ZERO = Decimal("0.00")
_HUNDRED = Decimal("100")


def _quantize_pct(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def ensure_owned_subject(db: Session, user_id: int, subject_id: int) -> Subject:
    subject = db.scalar(
        select(Subject).where(Subject.id == subject_id, Subject.user_id == user_id)
    )
    if subject is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found")
    return subject


def ensure_owned_topic(db: Session, user_id: int, topic_id: int) -> Topic:
    topic = db.scalar(select(Topic).where(Topic.id == topic_id, Topic.user_id == user_id))
    if topic is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")
    return topic


# ---------------------------------------------------------------------------
# Subjects
# ---------------------------------------------------------------------------


def create_subject(db: Session, user_id: int, payload: SubjectCreate) -> Subject:
    subject = Subject(user_id=user_id, **payload.model_dump())
    try:
        db.add(subject)
        db.commit()
        db.refresh(subject)
        return subject
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Subject with this name already exists",
        ) from exc


def list_subjects(
    db: Session, user_id: int, *, limit: int = 100, offset: int = 0
) -> list[Subject]:
    return list(
        db.scalars(
            select(Subject)
            .where(Subject.user_id == user_id)
            .order_by(Subject.name)
            .limit(limit)
            .offset(offset)
        ).all()
    )


def get_subject(db: Session, user_id: int, subject_id: int) -> Subject:
    return ensure_owned_subject(db, user_id, subject_id)


def update_subject(
    db: Session, user_id: int, subject_id: int, payload: SubjectUpdate
) -> Subject:
    subject = ensure_owned_subject(db, user_id, subject_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(subject, field, value)
    try:
        db.commit()
        db.refresh(subject)
        return subject
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Subject with this name already exists",
        ) from exc


def delete_subject(db: Session, user_id: int, subject_id: int) -> None:
    subject = ensure_owned_subject(db, user_id, subject_id)
    db.delete(subject)
    db.commit()


# ---------------------------------------------------------------------------
# Topics
# ---------------------------------------------------------------------------


def create_topic(db: Session, user_id: int, payload: TopicCreate) -> Topic:
    ensure_owned_subject(db, user_id, payload.subject_id)
    data = payload.model_dump()
    if data["status"] == "completed":
        data["completed_at"] = datetime.now(timezone.utc)
    topic = Topic(user_id=user_id, **data)
    db.add(topic)
    db.commit()
    db.refresh(topic)
    return topic


def list_topics(
    db: Session,
    user_id: int,
    *,
    subject_id: int | None = None,
    status_filter: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[Topic]:
    stmt = select(Topic).where(Topic.user_id == user_id)
    if subject_id is not None:
        stmt = stmt.where(Topic.subject_id == subject_id)
    if status_filter is not None:
        stmt = stmt.where(Topic.status == status_filter)
    return list(
        db.scalars(
            stmt.order_by(Topic.subject_id, Topic.order_index, Topic.id)
            .limit(limit)
            .offset(offset)
        ).all()
    )


def get_topic(db: Session, user_id: int, topic_id: int) -> Topic:
    return ensure_owned_topic(db, user_id, topic_id)


def update_topic(
    db: Session, user_id: int, topic_id: int, payload: TopicUpdate
) -> Topic:
    topic = ensure_owned_topic(db, user_id, topic_id)
    updates = payload.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(topic, field, value)
    if "status" in updates:
        if updates["status"] == "completed" and topic.completed_at is None:
            topic.completed_at = datetime.now(timezone.utc)
        elif updates["status"] != "completed":
            topic.completed_at = None
    db.commit()
    db.refresh(topic)
    return topic


def delete_topic(db: Session, user_id: int, topic_id: int) -> None:
    topic = ensure_owned_topic(db, user_id, topic_id)
    db.delete(topic)
    db.commit()


# ---------------------------------------------------------------------------
# Assignments
# ---------------------------------------------------------------------------


def _ensure_owned_assignment(db: Session, user_id: int, assignment_id: int) -> Assignment:
    item = db.scalar(
        select(Assignment).where(
            Assignment.id == assignment_id, Assignment.user_id == user_id
        )
    )
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Assignment not found"
        )
    return item


def create_assignment(
    db: Session, user_id: int, payload: AssignmentCreate
) -> Assignment:
    if payload.subject_id is not None:
        ensure_owned_subject(db, user_id, payload.subject_id)
    data = payload.model_dump()
    if data["status"] == "completed":
        data["completed_at"] = datetime.now(timezone.utc)
    item = Assignment(user_id=user_id, **data)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def list_assignments(
    db: Session,
    user_id: int,
    *,
    subject_id: int | None = None,
    status_filter: str | None = None,
    due_before: datetime | None = None,
    due_after: datetime | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[Assignment]:
    stmt = select(Assignment).where(Assignment.user_id == user_id)
    if subject_id is not None:
        stmt = stmt.where(Assignment.subject_id == subject_id)
    if status_filter is not None:
        stmt = stmt.where(Assignment.status == status_filter)
    if due_before is not None:
        stmt = stmt.where(Assignment.due_date <= due_before)
    if due_after is not None:
        stmt = stmt.where(Assignment.due_date >= due_after)
    return list(
        db.scalars(
            stmt.order_by(Assignment.due_date.asc().nullslast(), Assignment.id)
            .limit(limit)
            .offset(offset)
        ).all()
    )


def get_assignment(db: Session, user_id: int, assignment_id: int) -> Assignment:
    return _ensure_owned_assignment(db, user_id, assignment_id)


def update_assignment(
    db: Session, user_id: int, assignment_id: int, payload: AssignmentUpdate
) -> Assignment:
    item = _ensure_owned_assignment(db, user_id, assignment_id)
    updates = payload.model_dump(exclude_unset=True)
    if updates.get("subject_id") is not None:
        ensure_owned_subject(db, user_id, updates["subject_id"])
    for field, value in updates.items():
        setattr(item, field, value)
    if "status" in updates:
        if updates["status"] == "completed" and item.completed_at is None:
            item.completed_at = datetime.now(timezone.utc)
        elif updates["status"] != "completed":
            item.completed_at = None
    db.commit()
    db.refresh(item)
    return item


def complete_assignment(db: Session, user_id: int, assignment_id: int) -> Assignment:
    item = _ensure_owned_assignment(db, user_id, assignment_id)
    item.status = "completed"
    if item.completed_at is None:
        item.completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(item)
    return item


def delete_assignment(db: Session, user_id: int, assignment_id: int) -> None:
    item = _ensure_owned_assignment(db, user_id, assignment_id)
    db.delete(item)
    db.commit()


# ---------------------------------------------------------------------------
# Exams
# ---------------------------------------------------------------------------


def _ensure_owned_exam(db: Session, user_id: int, exam_id: int) -> Exam:
    exam = db.scalar(select(Exam).where(Exam.id == exam_id, Exam.user_id == user_id))
    if exam is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Exam not found")
    return exam


def create_exam(db: Session, user_id: int, payload: ExamCreate) -> Exam:
    if payload.subject_id is not None:
        ensure_owned_subject(db, user_id, payload.subject_id)
    exam = Exam(user_id=user_id, **payload.model_dump())
    db.add(exam)
    db.commit()
    db.refresh(exam)
    return exam


def list_exams(
    db: Session,
    user_id: int,
    *,
    subject_id: int | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[Exam]:
    stmt = select(Exam).where(Exam.user_id == user_id)
    if subject_id is not None:
        stmt = stmt.where(Exam.subject_id == subject_id)
    return list(
        db.scalars(stmt.order_by(Exam.exam_date.asc(), Exam.id).limit(limit).offset(offset)).all()
    )


def get_exam(db: Session, user_id: int, exam_id: int) -> Exam:
    return _ensure_owned_exam(db, user_id, exam_id)


def update_exam(db: Session, user_id: int, exam_id: int, payload: ExamUpdate) -> Exam:
    exam = _ensure_owned_exam(db, user_id, exam_id)
    updates = payload.model_dump(exclude_unset=True)
    if updates.get("subject_id") is not None:
        ensure_owned_subject(db, user_id, updates["subject_id"])
    for field, value in updates.items():
        setattr(exam, field, value)
    db.commit()
    db.refresh(exam)
    return exam


def delete_exam(db: Session, user_id: int, exam_id: int) -> None:
    exam = _ensure_owned_exam(db, user_id, exam_id)
    db.delete(exam)
    db.commit()


# ---------------------------------------------------------------------------
# Attendance
# ---------------------------------------------------------------------------


def _ensure_owned_attendance(
    db: Session, user_id: int, record_id: int
) -> AttendanceRecord:
    record = db.scalar(
        select(AttendanceRecord).where(
            AttendanceRecord.id == record_id, AttendanceRecord.user_id == user_id
        )
    )
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Attendance record not found"
        )
    return record


def create_attendance(
    db: Session, user_id: int, payload: AttendanceCreate
) -> AttendanceRecord:
    ensure_owned_subject(db, user_id, payload.subject_id)
    record = AttendanceRecord(user_id=user_id, **payload.model_dump())
    try:
        db.add(record)
        db.commit()
        db.refresh(record)
        return record
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Attendance record already exists for this subject and date",
        ) from exc


def list_attendance(
    db: Session,
    user_id: int,
    *,
    subject_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = 200,
    offset: int = 0,
) -> list[AttendanceRecord]:
    stmt = select(AttendanceRecord).where(AttendanceRecord.user_id == user_id)
    if subject_id is not None:
        stmt = stmt.where(AttendanceRecord.subject_id == subject_id)
    if date_from is not None:
        stmt = stmt.where(AttendanceRecord.attendance_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(AttendanceRecord.attendance_date <= date_to)
    return list(
        db.scalars(
            stmt.order_by(AttendanceRecord.attendance_date.desc(), AttendanceRecord.id)
            .limit(limit)
            .offset(offset)
        ).all()
    )


def update_attendance(
    db: Session, user_id: int, record_id: int, payload: AttendanceUpdate
) -> AttendanceRecord:
    record = _ensure_owned_attendance(db, user_id, record_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(record, field, value)
    db.commit()
    db.refresh(record)
    return record


def delete_attendance(db: Session, user_id: int, record_id: int) -> None:
    record = _ensure_owned_attendance(db, user_id, record_id)
    db.delete(record)
    db.commit()


def get_attendance_summary(db: Session, user_id: int) -> list[AttendanceSubjectSummary]:
    """Compute subject-wise attendance percentages (excused excluded from denominator)."""
    rows = db.execute(
        select(
            Subject.id,
            Subject.name,
            func.count(AttendanceRecord.id)
            .filter(AttendanceRecord.status == "present")
            .label("present"),
            func.count(AttendanceRecord.id)
            .filter(AttendanceRecord.status == "absent")
            .label("absent"),
            func.count(AttendanceRecord.id)
            .filter(AttendanceRecord.status == "excused")
            .label("excused"),
        )
        .outerjoin(
            AttendanceRecord,
            (AttendanceRecord.subject_id == Subject.id)
            & (AttendanceRecord.user_id == user_id),
        )
        .where(Subject.user_id == user_id)
        .group_by(Subject.id, Subject.name)
        .order_by(Subject.name)
    ).all()

    summaries: list[AttendanceSubjectSummary] = []
    for subject_id, subject_name, present, absent, excused in rows:
        counted = int(present) + int(absent)
        pct = (
            _quantize_pct((Decimal(present) / Decimal(counted)) * _HUNDRED)
            if counted > 0
            else _ZERO
        )
        summaries.append(
            AttendanceSubjectSummary(
                subject_id=subject_id,
                subject_name=subject_name,
                present=int(present),
                absent=int(absent),
                excused=int(excused),
                total_counted=counted,
                attendance_percentage=pct,
            )
        )
    return summaries
