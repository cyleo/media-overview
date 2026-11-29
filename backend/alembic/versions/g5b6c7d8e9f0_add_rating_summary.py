"""add rating and summary to mediaitem

Revision ID: g5b6c7d8e9f0
Revises: f4a5b6c7d8e9
Create Date: 2026-11-25 22:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel

revision: str = "g5b6c7d8e9f0"
down_revision: Union[str, Sequence[str], None] = "f4a5b6c7d8e9"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    existing = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("mediaitem")}
    if "rating" not in existing:
        op.add_column("mediaitem", sa.Column("rating", sa.Integer(), nullable=True))
    if "summary" not in existing:
        op.add_column("mediaitem", sa.Column("summary", sqlmodel.sql.sqltypes.AutoString(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("mediaitem") as batch_op:
        batch_op.drop_column("summary")
        batch_op.drop_column("rating")
