"""Enforce unique parent_token_id and drop redundant non-unique index.

Revision ID: 0004_unique_parent_token_id
Revises: 0003_refresh_token_safeguards
Create Date: 2026-12-30
"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004_unique_parent_token_id"
down_revision: Union[str, Sequence[str], None] = "0003_refresh_token_safeguards"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_refresh_tokens_parent_token_id",
        "refresh_tokens",
        ["parent_token_id"],
    )
    op.drop_index("ix_refresh_tokens_parent_token_id", table_name="refresh_tokens")


def downgrade() -> None:
    op.create_index(
        "ix_refresh_tokens_parent_token_id",
        "refresh_tokens",
        ["parent_token_id"],
    )
    op.drop_constraint(
        "uq_refresh_tokens_parent_token_id",
        "refresh_tokens",
        type_="unique",
    )
