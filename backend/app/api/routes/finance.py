from datetime import date

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.dependencies import get_db
from app.models.user import User
from app.schemas.finance import (
    BalanceResponse,
    BudgetCreate,
    BudgetResponse,
    BudgetUpdate,
    CategoryType,
    FinanceCategoryCreate,
    FinanceCategoryResponse,
    FinanceCategoryUpdate,
    FinanceSummaryResponse,
    TransactionCreate,
    TransactionResponse,
    TransactionType,
    TransactionUpdate,
)
from app.services import finance_service

router = APIRouter(prefix="/finance", tags=["Finance"])


# Categories
@router.post(
    "/categories",
    response_model=FinanceCategoryResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_category(
    payload: FinanceCategoryCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return finance_service.create_category(db, current_user.id, payload)


@router.get("/categories", response_model=list[FinanceCategoryResponse])
def list_categories(
    category_type: CategoryType | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return finance_service.list_categories(
        db, current_user.id, category_type=category_type
    )


@router.put("/categories/{category_id}", response_model=FinanceCategoryResponse)
def update_category(
    category_id: int,
    payload: FinanceCategoryUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return finance_service.update_category(db, current_user.id, category_id, payload)


@router.delete("/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_category(
    category_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    finance_service.delete_category(db, current_user.id, category_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# Transactions
@router.post(
    "/transactions",
    response_model=TransactionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_transaction(
    payload: TransactionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return finance_service.create_transaction(db, current_user.id, payload)


@router.get("/transactions", response_model=list[TransactionResponse])
def list_transactions(
    transaction_type: TransactionType | None = None,
    category_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return finance_service.list_transactions(
        db,
        current_user.id,
        transaction_type=transaction_type,
        category_id=category_id,
        date_from=date_from,
        date_to=date_to,
        limit=limit,
        offset=offset,
    )


@router.put("/transactions/{transaction_id}", response_model=TransactionResponse)
def update_transaction(
    transaction_id: int,
    payload: TransactionUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return finance_service.update_transaction(
        db, current_user.id, transaction_id, payload
    )


@router.delete("/transactions/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(
    transaction_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    finance_service.delete_transaction(db, current_user.id, transaction_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# Budgets
@router.post("/budgets", response_model=BudgetResponse, status_code=status.HTTP_201_CREATED)
def create_budget(
    payload: BudgetCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return finance_service.create_budget(db, current_user.id, payload)


@router.get("/budgets", response_model=list[BudgetResponse])
def list_budgets(
    year: int | None = Query(default=None, ge=2000, le=2100),
    month: int | None = Query(default=None, ge=1, le=12),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return finance_service.list_budgets(db, current_user.id, year=year, month=month)


@router.put("/budgets/{budget_id}", response_model=BudgetResponse)
def update_budget(
    budget_id: int,
    payload: BudgetUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return finance_service.update_budget(db, current_user.id, budget_id, payload)


@router.delete("/budgets/{budget_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_budget(
    budget_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    finance_service.delete_budget(db, current_user.id, budget_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# Derived Balance & Monthly Summary
@router.get("/balance", response_model=BalanceResponse)
def get_balance(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return finance_service.get_balance(db, current_user.id)


@router.get("/summary", response_model=FinanceSummaryResponse)
def get_summary(
    year: int = Query(default_factory=lambda: date.today().year, ge=2000, le=2100),
    month: int = Query(default_factory=lambda: date.today().month, ge=1, le=12),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return finance_service.get_monthly_summary(db, current_user.id, year=year, month=month)
