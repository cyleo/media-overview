"""add the indexes models.py declares but no earlier migration created

Revision ID: i7d8e9f0a1b2
Revises: h6c7d8e9f0a1
Create Date: 2026-11-26 09:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "i7d8e9f0a1b2"
down_revision: Union[str, Sequence[str], None] = "h6c7d8e9f0a1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

INDEXES = [
    ("ix_location_name", "location", "name"),
    ("ix_mediaitem_title", "mediaitem", "title"),
    ("ix_mediaitem_platform", "mediaitem", "platform"),
    ("ix_mediaitem_media_type", "mediaitem", "media_type"),
    ("ix_mediaitem_barcode", "mediaitem", "barcode"),
]


def _existing(inspector, table: str) -> set:
    return {i["name"] for i in inspector.get_indexes(table)} if inspector.has_table(table) else None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    for name, table, column in INDEXES:
        existing = _existing(inspector, table)
        if existing is not None and name not in existing:
            op.create_index(name, table, [column])


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    for name, table, _column in INDEXES:
        existing = _existing(inspector, table)
        if existing is not None and name in existing:
            op.drop_index(name, table_name=table)
