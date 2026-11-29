"""add external_url (IGDB/TMDB/OpenLibrary/AppleBooks/MusicBrainz/Scryfall link) to mediaitem

Revision ID: h6c7d8e9f0a1
Revises: g5b6c7d8e9f0
Create Date: 2026-11-25 22:38:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel

revision: str = "h6c7d8e9f0a1"
down_revision: Union[str, Sequence[str], None] = "g5b6c7d8e9f0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    existing = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("mediaitem")}
    if "external_url" not in existing:
        op.add_column("mediaitem", sa.Column("external_url", sqlmodel.sql.sqltypes.AutoString(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("mediaitem") as batch_op:
        batch_op.drop_column("external_url")
