"""add_litellm_settings

Revision ID: e2f3a4b5c6d7
Revises: d1e2f3a4b5c6
Create Date: 2026-10-12 18:38:00.000000

"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa
import sqlmodel

revision: str = 'e2f3a4b5c6d7'
down_revision: Union[str, Sequence[str], None] = 'd1e2f3a4b5c6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    with op.batch_alter_table('appsettings') as batch_op:
        try:
            batch_op.add_column(sa.Column('litellm_api_key', sqlmodel.sql.sqltypes.AutoString(), nullable=True))
        except Exception:
            pass
        try:
            batch_op.add_column(sa.Column('litellm_base_url', sqlmodel.sql.sqltypes.AutoString(), nullable=True, server_default='http://litellm:4000'))
        except Exception:
            pass
        try:
            batch_op.add_column(sa.Column('litellm_model', sqlmodel.sql.sqltypes.AutoString(), nullable=True, server_default='gemini/gemini-3.5-flash'))
        except Exception:
            pass

def downgrade() -> None:
    with op.batch_alter_table('appsettings') as batch_op:
        batch_op.drop_column('litellm_model')
        batch_op.drop_column('litellm_base_url')
        batch_op.drop_column('litellm_api_key')
