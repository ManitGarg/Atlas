from datetime import date, datetime

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.dependencies import get_db
from app.models.user import User
from app.schemas.academic import (
    AssignmentCreate,
    AssignmentResponse,
    AssignmentStatus,
    AssignmentUpdate,
    AttendanceCreate,
    AttendanceResponse,
    AttendanceSubjectSummary,
    AttendanceUpdate,
    ExamCreate,
    ExamResponse,
    ExamUpdate,
    SubjectCreate,
    SubjectResponse,
    SubjectUpdate,
    TopicCreate,
    TopicResponse,
    TopicStatus,
    TopicUpdate,
)
from app.services import academic_service

router = APIRouter(prefix="/academics", tags=["Academics"])


# Subjects
@router.post("/subjects", response_model=SubjectResponse, status_code=status.HTTP_201_CREATED)
def create_subject(
    payload: SubjectCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return academic_service.create_subject(db, current_user.id, payload)


@router.get("/subjects", response_model=list[SubjectResponse])
def list_subjects(
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return academic_service.list_subjects(db, current_user.id, limit=limit, offset=offset)


@router.get("/subjects/{subject_id}", response_model=SubjectResponse)
def get_subject(
    subject_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return academic_service.get_subject(db, current_user.id, subject_id)


@router.put("/subjects/{subject_id}", response_model=SubjectResponse)
def update_subject(
    subject_id: int,
    payload: SubjectUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return academic_service.update_subject(db, current_user.id, subject_id, payload)


@router.delete("/subjects/{subject_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_subject(
    subject_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    academic_service.delete_subject(db, current_user.id, subject_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# Topics
@router.post("/topics", response_model=TopicResponse, status_code=status.HTTP_201_CREATED)
def create_topic(
    payload: TopicCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return academic_service.create_topic(db, current_user.id, payload)


@router.get("/topics", response_model=list[TopicResponse])
def list_topics(
    subject_id: int | None = None,
    status_filter: TopicStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return academic_service.list_topics(
        db,
        current_user.id,
        subject_id=subject_id,
        status_filter=status_filter,
        limit=limit,
        offset=offset,
    )


@router.get("/topics/{topic_id}", response_model=TopicResponse)
def get_topic(
    topic_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return academic_service.get_topic(db, current_user.id, topic_id)


@router.put("/topics/{topic_id}", response_model=TopicResponse)
def update_topic(
    topic_id: int,
    payload: TopicUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return academic_service.update_topic(db, current_user.id, topic_id, payload)


@router.delete("/topics/{topic_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_topic(
    topic_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    academic_service.delete_topic(db, current_user.id, topic_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# Assignments
@router.post(
    "/assignments", response_model=AssignmentResponse, status_code=status.HTTP_201_CREATED
)
def create_assignment(
    payload: AssignmentCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return academic_service.create_assignment(db, current_user.id, payload)


@router.get("/assignments", response_model=list[AssignmentResponse])
def list_assignments(
    subject_id: int | None = None,
    status_filter: AssignmentStatus | None = Query(default=None, alias="status"),
    due_before: datetime | None = None,
    due_after: datetime | None = None,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return academic_service.list_assignments(
        db,
        current_user.id,
        subject_id=subject_id,
        status_filter=status_filter,
        due_before=due_before,
        due_after=due_after,
        limit=limit,
        offset=offset,
    )


@router.get("/assignments/{assignment_id}", response_model=AssignmentResponse)
def get_assignment(
    assignment_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return academic_service.get_assignment(db, current_user.id, assignment_id)


@router.put("/assignments/{assignment_id}", response_model=AssignmentResponse)
def update_assignment(
    assignment_id: int,
    payload: AssignmentUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return academic_service.update_assignment(db, current_user.id, assignment_id, payload)


@router.post("/assignments/{assignment_id}/complete", response_model=AssignmentResponse)
def complete_assignment(
    assignment_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return academic_service.complete_assignment(db, current_user.id, assignment_id)


@router.delete("/assignments/{assignment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_assignment(
    assignment_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    academic_service.delete_assignment(db, current_user.id, assignment_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# Exams
@router.post("/exams", response_model=ExamResponse, status_code=status.HTTP_201_CREATED)
def create_exam(
    payload: ExamCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return academic_service.create_exam(db, current_user.id, payload)


@router.get("/exams", response_model=list[ExamResponse])
def list_exams(
    subject_id: int | None = None,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return academic_service.list_exams(
        db, current_user.id, subject_id=subject_id, limit=limit, offset=offset
    )


@router.get("/exams/{exam_id}", response_model=ExamResponse)
def get_exam(
    exam_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return academic_service.get_exam(db, current_user.id, exam_id)


@router.put("/exams/{exam_id}", response_model=ExamResponse)
def update_exam(
    exam_id: int,
    payload: ExamUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return academic_service.update_exam(db, current_user.id, exam_id, payload)


@router.delete("/exams/{exam_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_exam(
    exam_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    academic_service.delete_exam(db, current_user.id, exam_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# Attendance
@router.post(
    "/attendance", response_model=AttendanceResponse, status_code=status.HTTP_201_CREATED
)
def create_attendance(
    payload: AttendanceCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return academic_service.create_attendance(db, current_user.id, payload)


@router.get("/attendance", response_model=list[AttendanceResponse])
def list_attendance(
    subject_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = Query(default=200, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return academic_service.list_attendance(
        db,
        current_user.id,
        subject_id=subject_id,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )


@router.get("/attendance/summary", response_model=list[AttendanceSubjectSummary])
def attendance_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return academic_service.get_attendance_summary(db, current_user.id)


@router.put("/attendance/{record_id}", response_model=AttendanceResponse)
def update_attendance(
    record_id: int,
    payload: AttendanceUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return academic_service.update_attendance(db, current_user.id, record_id, payload)


@router.delete("/attendance/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_attendance(
    record_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    academic_service.delete_attendance(db, current_user.id, record_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
