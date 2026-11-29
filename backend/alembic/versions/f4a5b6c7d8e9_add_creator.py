"""add creator (author for Books, artist for Music) to mediaitem

Revision ID: f4a5b6c7d8e9
Revises: e8f9a0b1c2d3
Create Date: 2026-11-25 19:20:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel

revision: str = "f4a5b6c7d8e9"
down_revision: Union[str, Sequence[str], None] = "e8f9a0b1c2d3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    existing = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("mediaitem")}
    if "creator" not in existing:
        op.add_column("mediaitem", sa.Column("creator", sqlmodel.sql.sqltypes.AutoString(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("mediaitem") as batch_op:
        batch_op.drop_column("creator")
