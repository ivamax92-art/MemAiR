"""user_stickers table

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-09 15:10:00.000000
"""
from alembic import op
import sqlalchemy as sa

revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'user_stickers',
        sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('path', sa.String(length=255), nullable=False),
        sa.Column('is_deleted', sa.Boolean(), server_default='false', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_user_stickers_user_id_users'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_user_stickers')),
    )
    op.create_index(op.f('ix_user_stickers_user_id'), 'user_stickers', ['user_id'], unique=False)


def downgrade():
    op.drop_index(op.f('ix_user_stickers_user_id'), table_name='user_stickers')
    op.drop_table('user_stickers')
