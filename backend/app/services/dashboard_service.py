from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.academic import Assignment, Exam
from app.models.knowledge import Note
from app.schemas.dashboard import DashboardSummaryResponse
from app.services.finance_service import get_monthly_summary
from app.services.study_service import get_study_analytics


def get_dashboard_summary(db: Session, user_id: int) -> DashboardSummaryResponse:
    """Aggregate live per-user data across all ATLAS modules."""
    now = datetime.now(timezone.utc)
    today = date.today()
    two_weeks = now + timedelta(days=14)
    thirty_days = now + timedelta(days=30)

    upcoming_assignments = list(
        db.scalars(
            select(Assignment)
            .where(
                Assignment.user_id == user_id,
                Assignment.status != "completed",
                Assignment.due_date.is_not(None),
                Assignment.due_date >= now - timedelta(days=1),
                Assignment.due_date <= two_weeks,
            )
            .order_by(Assignment.due_date.asc())
            .limit(5)
        ).all()
    )

    upcoming_exams = list(
        db.scalars(
            select(Exam)
            .where(
                Exam.user_id == user_id,
                Exam.exam_date >= now,
                Exam.exam_date <= thirty_days,
            )
            .order_by(Exam.exam_date.asc())
            .limit(5)
        ).all()
    )

    recent_notes = list(
        db.scalars(
            select(Note)
            .where(Note.user_id == user_id)
            .order_by(Note.updated_at.desc(), Note.id.desc())
            .limit(5)
        ).all()
    )

    study = get_study_analytics(db, user_id)
    finance = get_monthly_summary(db, user_id, year=today.year, month=today.month)

    return DashboardSummaryResponse(
        upcoming_assignments=upcoming_assignments,
        upcoming_exams=upcoming_exams,
        recent_notes=recent_notes,
        total_study_hours=study.total_study_hours,
        last_7_days_study_hours=study.last_7_days_hours,
        topic_completion_percentage=study.topic_completion_percentage,
        monthly_income=finance.monthly_income,
        monthly_pocket_money=finance.monthly_pocket_money,
        available_balance=finance.available_balance,
        monthly_expenses=finance.monthly_expenses,
        overall_budget_limit=finance.overall_budget_limit,
        budget_utilisation_percentage=finance.budget_utilisation_percentage,
    )
