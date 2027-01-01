from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CategoryType = Literal["income", "expense"]
TransactionType = Literal["income", "pocket_money", "expense"]


class FinanceCategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    category_type: CategoryType
    color: str | None = Field(default=None, max_length=32)


class FinanceCategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    color: str | None = Field(default=None, max_length=32)


class FinanceCategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    category_type: CategoryType
    color: str | None
    created_at: datetime
    updated_at: datetime


class TransactionCreate(BaseModel):
    category_id: int | None = None
    transaction_type: TransactionType
    amount: Decimal = Field(gt=Decimal("0"), max_digits=12, decimal_places=2)
    transaction_date: date
    description: str | None = Field(default=None, max_length=500)


class TransactionUpdate(BaseModel):
    category_id: int | None = None
    transaction_type: TransactionType | None = None
    amount: Decimal | None = Field(default=None, gt=Decimal("0"), max_digits=12, decimal_places=2)
    transaction_date: date | None = None
    description: str | None = Field(default=None, max_length=500)


class TransactionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    category_id: int | None
    transaction_type: TransactionType
    amount: Decimal
    transaction_date: date
    description: str | None
    created_at: datetime
    updated_at: datetime


class BudgetCreate(BaseModel):
    category_id: int | None = None
    year: int = Field(ge=2000, le=2100)
    month: int = Field(ge=1, le=12)
    amount_limit: Decimal = Field(gt=Decimal("0"), max_digits=12, decimal_places=2)


class BudgetUpdate(BaseModel):
    amount_limit: Decimal = Field(gt=Decimal("0"), max_digits=12, decimal_places=2)


class BudgetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    category_id: int | None
    year: int
    month: int
    amount_limit: Decimal
    created_at: datetime
    updated_at: datetime


class BalanceResponse(BaseModel):
    total_income: Decimal
    total_pocket_money: Decimal
    total_expenses: Decimal
    available_balance: Decimal


class CategoryBreakdownItem(BaseModel):
    category_id: int | None
    category_name: str
    total_amount: Decimal
    percentage_of_expenses: Decimal


class FinanceSummaryResponse(BaseModel):
    year: int
    month: int
    monthly_income: Decimal
    monthly_pocket_money: Decimal
    monthly_total_inflow: Decimal
    monthly_expenses: Decimal
    monthly_net: Decimal
    available_balance: Decimal
    overall_budget_limit: Decimal | None
    budget_utilisation_percentage: Decimal | None
    category_breakdown: list[CategoryBreakdownItem]
