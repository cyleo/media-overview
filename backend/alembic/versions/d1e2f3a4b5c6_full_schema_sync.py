"""full_schema_sync

Revision ID: d1e2f3a4b5c6
Revises: c0774b63b939
Create Date: 2026-10-08 21:45:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
import sqlmodel

revision: str = 'd1e2f3a4b5c6'
down_revision: Union[str, Sequence[str], None] = 'c0774b63b939'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    # AppSettings table
    op.create_table(
        'appsettings',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('gemini_api_key', sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column('openrouter_api_key', sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column('ai_provider', sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column('ollama_base_url', sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column('ollama_model', sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column('currency_symbol', sqlmodel.sql.sqltypes.AutoString(), nullable=False, server_default='€'),
        sa.Column('google_sheet_url', sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )

    # Add new columns to mediaitem if running on existing database
    with op.batch_alter_table('mediaitem') as batch_op:
        try:
            batch_op.add_column(sa.Column('year', sa.Integer(), nullable=True))
        except Exception:
            pass
        try:
            batch_op.add_column(sa.Column('source', sqlmodel.sql.sqltypes.AutoString(), nullable=True, server_default='manual'))
        except Exception:
            pass
        try:
            batch_op.add_column(sa.Column('created_at', sa.DateTime(), nullable=True))
            batch_op.add_column(sa.Column('updated_at', sa.DateTime(), nullable=True))
        except Exception:
            pass

def downgrade() -> None:
    op.drop_table('appsettings')
