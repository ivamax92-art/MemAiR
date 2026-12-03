"""complaints table

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-04 02:00:00.000000
"""
from alembic import op
import sqlalchemy as sa

revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        'complaints',
        sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
        sa.Column('meme_id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('reason', sa.Text(), nullable=True),
        sa.Column('status', sa.String(length=16), server_default='new', nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("status IN ('new', 'resolved', 'rejected')", name=op.f('ck_complaints_status')),
        sa.ForeignKeyConstraint(['meme_id'], ['memes.id'], name=op.f('fk_complaints_meme_id_memes'), ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_complaints_user_id_users'), ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_complaints')),
        sa.UniqueConstraint('meme_id', 'user_id', name='uq_complaints_meme_id_user_id'),
    )
    op.create_index(op.f('ix_complaints_meme_id'), 'complaints', ['meme_id'], unique=False)
    op.create_index(op.f('ix_complaints_user_id'), 'complaints', ['user_id'], unique=False)
    op.create_index('ix_complaints_meme_id_status', 'complaints', ['meme_id', 'status'], unique=False)


def downgrade():
    op.drop_index('ix_complaints_meme_id_status', table_name='complaints')
    op.drop_index(op.f('ix_complaints_user_id'), table_name='complaints')
    op.drop_index(op.f('ix_complaints_meme_id'), table_name='complaints')
    op.drop_table('complaints')
