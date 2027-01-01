from datetime import date

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.dependencies import get_db
from app.models.user import User
from app.schemas.study import (
    PlanStatus,
    PlanType,
    StudyAnalyticsResponse,
    StudyPlanCreate,
    StudyPlanResponse,
    StudyPlanUpdate,
    StudySessionCreate,
    StudySessionResponse,
    StudySessionUpdate,
    WeakTopicItem,
)
from app.services import study_service

router = APIRouter(prefix="/study", tags=["Study"])


# Study Plans
@router.post("/plans", response_model=StudyPlanResponse, status_code=status.HTTP_201_CREATED)
def create_plan(
    payload: StudyPlanCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return study_service.create_plan(db, current_user.id, payload)


@router.get("/plans", response_model=list[StudyPlanResponse])
def list_plans(
    date_from: date | None = None,
    date_to: date | None = None,
    plan_type: PlanType | None = None,
    status_filter: PlanStatus | None = Query(default=None, alias="status"),
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return study_service.list_plans(
        db,
        current_user.id,
        date_from=date_from,
        date_to=date_to,
        plan_type=plan_type,
        status_filter=status_filter,
        limit=limit,
        offset=offset,
    )


@router.put("/plans/{plan_id}", response_model=StudyPlanResponse)
def update_plan(
    plan_id: int,
    payload: StudyPlanUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return study_service.update_plan(db, current_user.id, plan_id, payload)


@router.delete("/plans/{plan_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_plan(
    plan_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    study_service.delete_plan(db, current_user.id, plan_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# Study Sessions
@router.post(
    "/sessions", response_model=StudySessionResponse, status_code=status.HTTP_201_CREATED
)
def create_session(
    payload: StudySessionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return study_service.create_session(db, current_user.id, payload)


@router.get("/sessions", response_model=list[StudySessionResponse])
def list_sessions(
    subject_id: int | None = None,
    topic_id: int | None = None,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return study_service.list_sessions(
        db,
        current_user.id,
        subject_id=subject_id,
        topic_id=topic_id,
        limit=limit,
        offset=offset,
    )


@router.put("/sessions/{session_id}", response_model=StudySessionResponse)
def update_session(
    session_id: int,
    payload: StudySessionUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return study_service.update_session(db, current_user.id, session_id, payload)


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(
    session_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    study_service.delete_session(db, current_user.id, session_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# Weak Topics, Revision Suggestions & Analytics
@router.get("/weak-topics", response_model=list[WeakTopicItem])
def weak_topics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return study_service.get_weak_topics(db, current_user.id)


@router.get("/revision-suggestions", response_model=list[WeakTopicItem])
def revision_suggestions(
    stale_days: int = Query(default=7, ge=1, le=90),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return study_service.get_revision_suggestions(
        db, current_user.id, stale_days=stale_days
    )


@router.get("/analytics", response_model=StudyAnalyticsResponse)
def study_analytics(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return study_service.get_study_analytics(db, current_user.id)
