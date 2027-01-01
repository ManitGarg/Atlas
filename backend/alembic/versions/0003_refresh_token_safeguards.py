"""Add self-reference checks, unique replaced_by_token_id, and parent FK index.

Revision ID: 0003_refresh_token_safeguards
Revises: 0002_users_and_refresh_tokens
Create Date: 2026-12-30
"""
from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003_refresh_token_safeguards"
down_revision: Union[str, Sequence[str], None] = "0002_users_and_refresh_tokens"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_check_constraint(
        "parent_not_self",
        "refresh_tokens",
        "parent_token_id IS NULL OR parent_token_id <> id",
    )
    op.create_check_constraint(
        "replaced_by_not_self",
        "refresh_tokens",
        "replaced_by_token_id IS NULL OR replaced_by_token_id <> id",
    )
    op.create_unique_constraint(
        "uq_refresh_tokens_replaced_by_token_id",
        "refresh_tokens",
        ["replaced_by_token_id"],
    )
    op.create_index(
        "ix_refresh_tokens_parent_token_id",
        "refresh_tokens",
        ["parent_token_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_refresh_tokens_parent_token_id", table_name="refresh_tokens")
    op.drop_constraint(
        "uq_refresh_tokens_replaced_by_token_id",
        "refresh_tokens",
        type_="unique",
    )
    op.drop_constraint("replaced_by_not_self", "refresh_tokens", type_="check")
    op.drop_constraint("parent_not_self", "refresh_tokens", type_="check")
