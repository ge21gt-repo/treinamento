"""cursos obrigatorio (issue 136)

Revision ID: df248fe6df74
Revises: 1f9d121e66b1
Create Date: 2026-12-01 11:28:50.215302
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'df248fe6df74'
down_revision: Union[str, None] = '1f9d121e66b1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "cursos",
        sa.Column("obrigatorio", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        schema="lms",
    )


def downgrade() -> None:
    op.drop_column("cursos", "obrigatorio", schema="lms")
