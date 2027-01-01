from decimal import Decimal

from pydantic import BaseModel

from app.schemas.academic import AssignmentResponse, ExamResponse
from app.schemas.knowledge import NoteResponse


class DashboardSummaryResponse(BaseModel):
    upcoming_assignments: list[AssignmentResponse]
    upcoming_exams: list[ExamResponse]
    recent_notes: list[NoteResponse]
    total_study_hours: Decimal
    last_7_days_study_hours: Decimal
    topic_completion_percentage: Decimal
    monthly_income: Decimal
    monthly_pocket_money: Decimal
    available_balance: Decimal
    monthly_expenses: Decimal
    overall_budget_limit: Decimal | None
    budget_utilisation_percentage: Decimal | None
