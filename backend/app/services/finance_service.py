from calendar import monthrange
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.finance import Budget, FinanceCategory, Transaction
from app.schemas.finance import (
    BalanceResponse,
    BudgetCreate,
    BudgetUpdate,
    CategoryBreakdownItem,
    FinanceCategoryCreate,
    FinanceCategoryUpdate,
    FinanceSummaryResponse,
    TransactionCreate,
    TransactionUpdate,
)

_ZERO = Decimal("0.00")


def _money(value: Decimal | int | None) -> Decimal:
    if value is None:
        return _ZERO
    return Decimal(value).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _ensure_owned_category(
    db: Session, user_id: int, category_id: int
) -> FinanceCategory:
    cat = db.scalar(
        select(FinanceCategory).where(
            FinanceCategory.id == category_id, FinanceCategory.user_id == user_id
        )
    )
    if cat is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Category not found"
        )
    return cat


def _ensure_owned_transaction(
    db: Session, user_id: int, transaction_id: int
) -> Transaction:
    tx = db.scalar(
        select(Transaction).where(
            Transaction.id == transaction_id, Transaction.user_id == user_id
        )
    )
    if tx is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found"
        )
    return tx


def _ensure_owned_budget(db: Session, user_id: int, budget_id: int) -> Budget:
    budget = db.scalar(
        select(Budget).where(Budget.id == budget_id, Budget.user_id == user_id)
    )
    if budget is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Budget not found"
        )
    return budget


# ---------------------------------------------------------------------------
# Categories
# ---------------------------------------------------------------------------


def create_category(
    db: Session, user_id: int, payload: FinanceCategoryCreate
) -> FinanceCategory:
    cat = FinanceCategory(user_id=user_id, **payload.model_dump())
    try:
        db.add(cat)
        db.commit()
        db.refresh(cat)
        return cat
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Category with this name and type already exists",
        ) from exc


def list_categories(
    db: Session, user_id: int, *, category_type: str | None = None
) -> list[FinanceCategory]:
    stmt = select(FinanceCategory).where(FinanceCategory.user_id == user_id)
    if category_type is not None:
        stmt = stmt.where(FinanceCategory.category_type == category_type)
    return list(db.scalars(stmt.order_by(FinanceCategory.category_type, FinanceCategory.name)).all())


def update_category(
    db: Session, user_id: int, category_id: int, payload: FinanceCategoryUpdate
) -> FinanceCategory:
    cat = _ensure_owned_category(db, user_id, category_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(cat, field, value)
    try:
        db.commit()
        db.refresh(cat)
        return cat
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Category with this name and type already exists",
        ) from exc


def delete_category(db: Session, user_id: int, category_id: int) -> None:
    cat = _ensure_owned_category(db, user_id, category_id)
    db.delete(cat)
    db.commit()


# ---------------------------------------------------------------------------
# Transactions
# ---------------------------------------------------------------------------


def create_transaction(
    db: Session, user_id: int, payload: TransactionCreate
) -> Transaction:
    if payload.category_id is not None:
        _ensure_owned_category(db, user_id, payload.category_id)
    tx = Transaction(user_id=user_id, **payload.model_dump())
    db.add(tx)
    db.commit()
    db.refresh(tx)
    return tx


def list_transactions(
    db: Session,
    user_id: int,
    *,
    transaction_type: str | None = None,
    category_id: int | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = 100,
    offset: int = 0,
) -> list[Transaction]:
    stmt = select(Transaction).where(Transaction.user_id == user_id)
    if transaction_type is not None:
        stmt = stmt.where(Transaction.transaction_type == transaction_type)
    if category_id is not None:
        stmt = stmt.where(Transaction.category_id == category_id)
    if date_from is not None:
        stmt = stmt.where(Transaction.transaction_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(Transaction.transaction_date <= date_to)
    return list(
        db.scalars(
            stmt.order_by(Transaction.transaction_date.desc(), Transaction.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )


def update_transaction(
    db: Session, user_id: int, transaction_id: int, payload: TransactionUpdate
) -> Transaction:
    tx = _ensure_owned_transaction(db, user_id, transaction_id)
    updates = payload.model_dump(exclude_unset=True)
    if updates.get("category_id") is not None:
        _ensure_owned_category(db, user_id, updates["category_id"])
    for field, value in updates.items():
        setattr(tx, field, value)
    db.commit()
    db.refresh(tx)
    return tx


def delete_transaction(db: Session, user_id: int, transaction_id: int) -> None:
    tx = _ensure_owned_transaction(db, user_id, transaction_id)
    db.delete(tx)
    db.commit()


# ---------------------------------------------------------------------------
# Budgets
# ---------------------------------------------------------------------------


def create_budget(db: Session, user_id: int, payload: BudgetCreate) -> Budget:
    if payload.category_id is not None:
        _ensure_owned_category(db, user_id, payload.category_id)
    budget = Budget(user_id=user_id, **payload.model_dump())
    try:
        db.add(budget)
        db.commit()
        db.refresh(budget)
        return budget
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Budget already exists for this month and category",
        ) from exc


def list_budgets(
    db: Session,
    user_id: int,
    *,
    year: int | None = None,
    month: int | None = None,
) -> list[Budget]:
    stmt = select(Budget).where(Budget.user_id == user_id)
    if year is not None:
        stmt = stmt.where(Budget.year == year)
    if month is not None:
        stmt = stmt.where(Budget.month == month)
    return list(
        db.scalars(
            stmt.order_by(Budget.year.desc(), Budget.month.desc(), Budget.category_id.nullsfirst())
        ).all()
    )


def update_budget(
    db: Session, user_id: int, budget_id: int, payload: BudgetUpdate
) -> Budget:
    budget = _ensure_owned_budget(db, user_id, budget_id)
    budget.amount_limit = payload.amount_limit
    db.commit()
    db.refresh(budget)
    return budget


def delete_budget(db: Session, user_id: int, budget_id: int) -> None:
    budget = _ensure_owned_budget(db, user_id, budget_id)
    db.delete(budget)
    db.commit()


# ---------------------------------------------------------------------------
# Derived Balance & Monthly Summary (Decimal-only arithmetic)
# ---------------------------------------------------------------------------


def get_balance(db: Session, user_id: int) -> BalanceResponse:
    income, pocket, expenses = db.execute(
        select(
            func.coalesce(
                func.sum(Transaction.amount).filter(
                    Transaction.transaction_type == "income"
                ),
                0,
            ),
            func.coalesce(
                func.sum(Transaction.amount).filter(
                    Transaction.transaction_type == "pocket_money"
                ),
                0,
            ),
            func.coalesce(
                func.sum(Transaction.amount).filter(
                    Transaction.transaction_type == "expense"
                ),
                0,
            ),
        ).where(Transaction.user_id == user_id)
    ).one()

    d_income = _money(income)
    d_pocket = _money(pocket)
    d_expenses = _money(expenses)
    return BalanceResponse(
        total_income=d_income,
        total_pocket_money=d_pocket,
        total_expenses=d_expenses,
        available_balance=d_income + d_pocket - d_expenses,
    )


def get_monthly_summary(
    db: Session, user_id: int, *, year: int, month: int
) -> FinanceSummaryResponse:
    first_day = date(year, month, 1)
    last_day = date(year, month, monthrange(year, month)[1])

    m_income, m_pocket, m_expenses = db.execute(
        select(
            func.coalesce(
                func.sum(Transaction.amount).filter(
                    Transaction.transaction_type == "income"
                ),
                0,
            ),
            func.coalesce(
                func.sum(Transaction.amount).filter(
                    Transaction.transaction_type == "pocket_money"
                ),
                0,
            ),
            func.coalesce(
                func.sum(Transaction.amount).filter(
                    Transaction.transaction_type == "expense"
                ),
                0,
            ),
        ).where(
            Transaction.user_id == user_id,
            Transaction.transaction_date >= first_day,
            Transaction.transaction_date <= last_day,
        )
    ).one()

    d_income = _money(m_income)
    d_pocket = _money(m_pocket)
    d_inflow = d_income + d_pocket
    d_expenses = _money(m_expenses)
    d_net = d_inflow - d_expenses

    balance = get_balance(db, user_id)

    overall_limit = db.scalar(
        select(Budget.amount_limit).where(
            Budget.user_id == user_id,
            Budget.year == year,
            Budget.month == month,
            Budget.category_id.is_(None),
        )
    )
    d_limit = _money(overall_limit) if overall_limit is not None else None
    utilisation = (
        _money((d_expenses / d_limit) * Decimal("100"))
        if d_limit is not None and d_limit > _ZERO
        else None
    )

    breakdown_rows = db.execute(
        select(
            Transaction.category_id,
            func.coalesce(FinanceCategory.name, "Uncategorized").label("cat_name"),
            func.sum(Transaction.amount).label("total"),
        )
        .outerjoin(
            FinanceCategory,
            (FinanceCategory.id == Transaction.category_id)
            & (FinanceCategory.user_id == user_id),
        )
        .where(
            Transaction.user_id == user_id,
            Transaction.transaction_type == "expense",
            Transaction.transaction_date >= first_day,
            Transaction.transaction_date <= last_day,
        )
        .group_by(Transaction.category_id, FinanceCategory.name)
        .order_by(func.sum(Transaction.amount).desc())
    ).all()

    breakdown = [
        CategoryBreakdownItem(
            category_id=cat_id,
            category_name=cat_name,
            total_amount=_money(total),
            percentage_of_expenses=(
                _money((_money(total) / d_expenses) * Decimal("100"))
                if d_expenses > _ZERO
                else _ZERO
            ),
        )
        for cat_id, cat_name, total in breakdown_rows
    ]

    return FinanceSummaryResponse(
        year=year,
        month=month,
        monthly_income=d_income,
        monthly_pocket_money=d_pocket,
        monthly_total_inflow=d_inflow,
        monthly_expenses=d_expenses,
        monthly_net=d_net,
        available_balance=balance.available_balance,
        overall_budget_limit=d_limit,
        budget_utilisation_percentage=utilisation,
        category_breakdown=breakdown,
    )
