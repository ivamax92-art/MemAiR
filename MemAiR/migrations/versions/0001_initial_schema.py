"""initial schema

Revision ID: 0001
Revises: 
Create Date: 2026-12-03 19:29:00.848887
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
    op.create_table('achievements',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('name', sa.String(length=255), nullable=False),
    sa.Column('threshold', sa.Integer(), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_achievements')),
    sa.UniqueConstraint('threshold', name=op.f('uq_achievements_threshold'))
    )
    op.create_table('topics',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('name', sa.String(length=255), nullable=False),
    sa.Column('is_forbidden', sa.Boolean(), server_default='false', nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_topics')),
    sa.UniqueConstraint('name', name=op.f('uq_topics_name'))
    )
    op.create_table('users',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('email', sa.String(length=64), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('display_name', sa.String(length=20), nullable=False),
    sa.Column('avatar_path', sa.String(length=255), nullable=True),
    sa.Column('role', sa.String(length=16), server_default='user', nullable=False),
    sa.Column('is_blocked', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("role IN ('user', 'admin')", name=op.f('ck_users_role')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
    sa.UniqueConstraint('email', name=op.f('uq_users_email'))
    )
    op.create_table('ai_settings',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('key', sa.String(length=255), nullable=False),
    sa.Column('value', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('updated_by', sa.Uuid(), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['updated_by'], ['users.id'], name=op.f('fk_ai_settings_updated_by_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_ai_settings')),
    sa.UniqueConstraint('key', name=op.f('uq_ai_settings_key'))
    )
    op.create_table('password_reset_tokens',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('token_hash', sa.String(length=255), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('used', sa.Boolean(), server_default='false', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_password_reset_tokens_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_password_reset_tokens')),
    sa.UniqueConstraint('token_hash', name=op.f('uq_password_reset_tokens_token_hash'))
    )
    op.create_index(op.f('ix_password_reset_tokens_user_id'), 'password_reset_tokens', ['user_id'], unique=False)
    op.create_table('sessions',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('token_hash', sa.String(length=255), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_sessions_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_sessions')),
    sa.UniqueConstraint('token_hash', name=op.f('uq_sessions_token_hash'))
    )
    op.create_index(op.f('ix_sessions_user_id'), 'sessions', ['user_id'], unique=False)
    op.create_table('templates',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('owner_id', sa.Uuid(), nullable=True),
    sa.Column('name', sa.String(length=50), nullable=False),
    sa.Column('image_path', sa.String(length=255), nullable=False),
    sa.Column('popularity', sa.Integer(), server_default='0', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['owner_id'], ['users.id'], name=op.f('fk_templates_owner_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_templates'))
    )
    op.create_index(op.f('ix_templates_owner_id'), 'templates', ['owner_id'], unique=False)
    op.create_table('user_achievements',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('achievement_id', sa.Uuid(), nullable=False),
    sa.Column('awarded_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['achievement_id'], ['achievements.id'], name=op.f('fk_user_achievements_achievement_id_achievements'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_user_achievements_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', 'achievement_id', name=op.f('pk_user_achievements'))
    )
    op.create_table('memes',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('author_id', sa.Uuid(), nullable=False),
    sa.Column('template_id', sa.Uuid(), nullable=True),
    sa.Column('title', sa.String(length=255), nullable=True),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('prompt', sa.Text(), nullable=True),
    sa.Column('status', sa.String(length=20), server_default='draft', nullable=False),
    sa.Column('image_path', sa.String(length=255), nullable=True),
    sa.Column('canvas_width', sa.Integer(), nullable=True),
    sa.Column('canvas_height', sa.Integer(), nullable=True),
    sa.Column('ai_score', sa.SmallInteger(), nullable=True),
    sa.Column('user_satisfaction', sa.SmallInteger(), nullable=True),
    sa.Column('regen_count', sa.Integer(), server_default='0', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('published_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("status IN ('draft', 'saved', 'on_moderation', 'published', 'rejected')", name=op.f('ck_memes_status')),
    sa.CheckConstraint('ai_score BETWEEN 0 AND 100', name=op.f('ck_memes_ai_score')),
    sa.CheckConstraint('regen_count >= 0', name=op.f('ck_memes_regen_count')),
    sa.CheckConstraint('user_satisfaction BETWEEN 0 AND 100', name=op.f('ck_memes_user_satisfaction')),
    sa.ForeignKeyConstraint(['author_id'], ['users.id'], name=op.f('fk_memes_author_id_users'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['template_id'], ['templates.id'], name=op.f('fk_memes_template_id_templates'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_memes'))
    )
    op.create_index(op.f('ix_memes_author_id'), 'memes', ['author_id'], unique=False)
    op.create_index('ix_memes_status_published_at', 'memes', ['status', 'published_at'], unique=False)
    op.create_index(op.f('ix_memes_template_id'), 'memes', ['template_id'], unique=False)
    op.create_table('template_text_areas',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('template_id', sa.Uuid(), nullable=False),
    sa.Column('x', sa.REAL(), server_default='0', nullable=False),
    sa.Column('y', sa.REAL(), server_default='0', nullable=False),
    sa.Column('width', sa.REAL(), nullable=False),
    sa.Column('height', sa.REAL(), nullable=False),
    sa.Column('font', sa.String(length=64), nullable=True),
    sa.Column('font_size', sa.Integer(), nullable=True),
    sa.Column('color', sa.String(length=16), nullable=True),
    sa.Column('z_index', sa.Integer(), server_default='0', nullable=False),
    sa.ForeignKeyConstraint(['template_id'], ['templates.id'], name=op.f('fk_template_text_areas_template_id_templates'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_template_text_areas'))
    )
    op.create_index(op.f('ix_template_text_areas_template_id'), 'template_text_areas', ['template_id'], unique=False)
    op.create_table('layers',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('meme_id', sa.Uuid(), nullable=False),
    sa.Column('name', sa.String(length=64), nullable=True),
    sa.Column('z_index', sa.Integer(), nullable=False),
    sa.Column('layer_type', sa.String(length=16), nullable=False),
    sa.Column('content', sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), 'postgresql'), nullable=False),
    sa.Column('opacity', sa.REAL(), server_default='1', nullable=False),
    sa.Column('visible', sa.Boolean(), server_default='true', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("layer_type IN ('image', 'text', 'sticker', 'drawing')", name=op.f('ck_layers_layer_type')),
    sa.CheckConstraint('opacity >= 0 AND opacity <= 1', name=op.f('ck_layers_opacity')),
    sa.ForeignKeyConstraint(['meme_id'], ['memes.id'], name=op.f('fk_layers_meme_id_memes'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_layers'))
    )
    op.create_index('ix_layers_meme_id_z_index', 'layers', ['meme_id', 'z_index'], unique=False)
    op.create_table('meme_topics',
    sa.Column('meme_id', sa.Uuid(), nullable=False),
    sa.Column('topic_id', sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(['meme_id'], ['memes.id'], name=op.f('fk_meme_topics_meme_id_memes'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['topic_id'], ['topics.id'], name=op.f('fk_meme_topics_topic_id_topics'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('meme_id', 'topic_id', name=op.f('pk_meme_topics'))
    )
    op.create_index(op.f('ix_meme_topics_topic_id'), 'meme_topics', ['topic_id'], unique=False)
    op.create_table('moderation_log',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('meme_id', sa.Uuid(), nullable=True),
    sa.Column('target_user_id', sa.Uuid(), nullable=True),
    sa.Column('admin_id', sa.Uuid(), nullable=True),
    sa.Column('action', sa.String(length=16), nullable=False),
    sa.Column('reason', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("action IN ('approve', 'reject', 'edit', 'delete', 'block', 'unblock', 'auto_check')", name=op.f('ck_moderation_log_action')),
    sa.ForeignKeyConstraint(['admin_id'], ['users.id'], name=op.f('fk_moderation_log_admin_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['meme_id'], ['memes.id'], name=op.f('fk_moderation_log_meme_id_memes'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['target_user_id'], ['users.id'], name=op.f('fk_moderation_log_target_user_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_moderation_log'))
    )
    op.create_index(op.f('ix_moderation_log_meme_id'), 'moderation_log', ['meme_id'], unique=False)
    op.create_index(op.f('ix_moderation_log_target_user_id'), 'moderation_log', ['target_user_id'], unique=False)
    op.create_table('votes',
    sa.Column('id', sa.Uuid(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('meme_id', sa.Uuid(), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('value', sa.SmallInteger(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('value IN (-1, 1)', name=op.f('ck_votes_value')),
    sa.ForeignKeyConstraint(['meme_id'], ['memes.id'], name=op.f('fk_votes_meme_id_memes'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_votes_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_votes')),
    sa.UniqueConstraint('meme_id', 'user_id', name='uq_votes_meme_id_user_id')
    )
    op.create_index(op.f('ix_votes_user_id'), 'votes', ['user_id'], unique=False)


def downgrade():
    op.drop_index(op.f('ix_votes_user_id'), table_name='votes')
    op.drop_table('votes')
    op.drop_index(op.f('ix_moderation_log_target_user_id'), table_name='moderation_log')
    op.drop_index(op.f('ix_moderation_log_meme_id'), table_name='moderation_log')
    op.drop_table('moderation_log')
    op.drop_index(op.f('ix_meme_topics_topic_id'), table_name='meme_topics')
    op.drop_table('meme_topics')
    op.drop_index('ix_layers_meme_id_z_index', table_name='layers')
    op.drop_table('layers')
    op.drop_index(op.f('ix_template_text_areas_template_id'), table_name='template_text_areas')
    op.drop_table('template_text_areas')
    op.drop_index(op.f('ix_memes_template_id'), table_name='memes')
    op.drop_index('ix_memes_status_published_at', table_name='memes')
    op.drop_index(op.f('ix_memes_author_id'), table_name='memes')
    op.drop_table('memes')
    op.drop_table('user_achievements')
    op.drop_index(op.f('ix_templates_owner_id'), table_name='templates')
    op.drop_table('templates')
    op.drop_index(op.f('ix_sessions_user_id'), table_name='sessions')
    op.drop_table('sessions')
    op.drop_index(op.f('ix_password_reset_tokens_user_id'), table_name='password_reset_tokens')
    op.drop_table('password_reset_tokens')
    op.drop_table('ai_settings')
    op.drop_table('users')
    op.drop_table('topics')
    op.drop_table('achievements')
