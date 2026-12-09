"""templates.source_url column

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-09 15:40:00.000000
"""
from alembic import op
import sqlalchemy as sa

revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('templates', sa.Column('source_url', sa.String(length=255), nullable=True))
    op.create_index(op.f('ix_templates_source_url'), 'templates', ['source_url'], unique=False)


def downgrade():
    op.drop_index(op.f('ix_templates_source_url'), table_name='templates')
    op.drop_column('templates', 'source_url')
