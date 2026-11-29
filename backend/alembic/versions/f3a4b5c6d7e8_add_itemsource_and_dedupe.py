"""add_itemsource_and_dedupe

Revision ID: f3a4b5c6d7e8
Revises: e2f3a4b5c6d7
Create Date: 2026-11-20 10:55:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import sqlmodel

revision: str = "f3a4b5c6d7e8"
down_revision: Union[str, Sequence[str], None] = "e2f3a4b5c6d7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    existing_cols = {c["name"] for c in inspector.get_columns("mediaitem")}
    if "normalized_title" not in existing_cols:
        op.add_column(
            "mediaitem",
            sa.Column("normalized_title", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        )
    existing_indexes = {idx["name"] for idx in inspector.get_indexes("mediaitem")}
    if "ix_mediaitem_normalized_title" not in existing_indexes:
        op.create_index("ix_mediaitem_normalized_title", "mediaitem", ["normalized_title"])

    if not inspector.has_table("itemsource"):
        op.create_table(
            "itemsource",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("item_id", sa.Uuid(), nullable=False),
            sa.Column("source", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
            sa.Column("external_ref", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
            sa.Column("receipt_url", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
            sa.Column("purchase_date", sa.DateTime(), nullable=True),
            sa.Column("purchase_price", sa.Float(), nullable=True),
            sa.Column("store", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
            sa.Column("image_url", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.CheckConstraint(
                "source IN ('paperless', 'snap', 'manual', 'gemini', 'sheets')",
                name="ck_itemsource_source",
            ),
            sa.ForeignKeyConstraint(["item_id"], ["mediaitem.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("external_ref", name="uq_itemsource_external_ref"),
        )
        op.create_index("ix_itemsource_item_id", "itemsource", ["item_id"])
        op.create_index("ix_itemsource_source", "itemsource", ["source"])
        op.create_index("ix_itemsource_external_ref", "itemsource", ["external_ref"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_itemsource_external_ref", table_name="itemsource")
    op.drop_index("ix_itemsource_source", table_name="itemsource")
    op.drop_index("ix_itemsource_item_id", table_name="itemsource")
    op.drop_table("itemsource")
    op.drop_index("ix_mediaitem_normalized_title", table_name="mediaitem")
    op.drop_column("mediaitem", "normalized_title")
