"""SQLAlchemy-модели всех таблиц базы данных.

Источник истины — ER-схема «Memair-bd.png» и раздел «Проект подсистем → Классы моделей»
документа проектирования (они совпадают). Текстовые таблицы в разделе «Таблицы базы данных»
устарели и местами расходятся со схемой.
"""
import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    REAL,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base

# В PostgreSQL — JSONB, в SQLite (тесты) — обычный JSON
JsonB = JSON().with_variant(JSONB(), "postgresql")

USER_ROLES = ("user", "admin")
MEME_STATUSES = ("draft", "saved", "on_moderation", "published", "rejected")
LAYER_TYPES = ("image", "text", "sticker", "drawing")
MODERATION_ACTIONS = ("approve", "reject", "edit", "delete", "block", "unblock", "auto_check")
COMPLAINT_STATUSES = ("new", "resolved", "rejected")


def _in(column, values):
    quoted = ", ".join(f"'{v}'" for v in values)
    return f"{column} IN ({quoted})"


def _pk():
    # uuid4 генерируется в Python; gen_random_uuid() — default на стороне PostgreSQL (pgcrypto)
    return mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4, server_default=text("gen_random_uuid()")
    )


def _created_at():
    return mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


def _updated_at():
    return mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


# ----------------------------------------------------------------------------- users


class User(Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint(_in("role", USER_ROLES), name="role"),)

    id: Mapped[uuid.UUID] = _pk()
    email: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(20), nullable=False)
    avatar_path: Mapped[str | None] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="user", server_default="user")
    is_blocked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()

    memes: Mapped[list["Meme"]] = relationship(back_populates="author", passive_deletes=True)
    achievements: Mapped[list["UserAchievement"]] = relationship(
        back_populates="user", passive_deletes=True, order_by="UserAchievement.awarded_at"
    )

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"

    # Совместимость с существующими Jinja-шаблонами (user.name, user.avatar)
    @property
    def name(self) -> str:
        return self.display_name

    @property
    def avatar(self) -> str | None:
        from flask import url_for

        return url_for("static", filename=self.avatar_path) if self.avatar_path else None

    @property
    def achievement_names(self) -> list[str]:
        return [ua.achievement.name for ua in self.achievements]


class Session(Base):
    """Серверная запись JWT-сессии: позволяет делать logout и аннулировать токены при блокировке."""

    __tablename__ = "sessions"

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)  # sha256(jti)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = _created_at()

    user: Mapped[User] = relationship()


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    token_hash: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    created_at: Mapped[datetime] = _created_at()

    user: Mapped[User] = relationship()


# ----------------------------------------------------------------------------- content


class Template(Base):
    __tablename__ = "templates"

    id: Mapped[uuid.UUID] = _pk()
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )  # NULL — системный шаблон
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    image_path: Mapped[str] = mapped_column(String(255), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(255), index=True)
    popularity: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()

    owner: Mapped[User | None] = relationship()
    text_areas: Mapped[list["TemplateTextArea"]] = relationship(
        back_populates="template",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="TemplateTextArea.z_index",
    )


class TemplateTextArea(Base):
    __tablename__ = "template_text_areas"

    id: Mapped[uuid.UUID] = _pk()
    template_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("templates.id", ondelete="CASCADE"), nullable=False, index=True
    )
    x: Mapped[float] = mapped_column(REAL, nullable=False, default=0, server_default="0")
    y: Mapped[float] = mapped_column(REAL, nullable=False, default=0, server_default="0")
    width: Mapped[float] = mapped_column(REAL, nullable=False)
    height: Mapped[float] = mapped_column(REAL, nullable=False)
    font: Mapped[str | None] = mapped_column(String(64))
    font_size: Mapped[int | None] = mapped_column(Integer)
    color: Mapped[str | None] = mapped_column(String(16))
    z_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")

    template: Mapped[Template] = relationship(back_populates="text_areas")


class Meme(Base):
    __tablename__ = "memes"
    __table_args__ = (
        CheckConstraint(_in("status", MEME_STATUSES), name="status"),
        CheckConstraint("ai_score BETWEEN 0 AND 100", name="ai_score"),
        CheckConstraint("user_satisfaction BETWEEN 0 AND 100", name="user_satisfaction"),
        CheckConstraint("regen_count >= 0", name="regen_count"),
        Index("ix_memes_status_published_at", "status", "published_at"),
    )

    id: Mapped[uuid.UUID] = _pk()
    author_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    template_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("templates.id", ondelete="SET NULL"), index=True
    )
    title: Mapped[str | None] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    prompt: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="draft", server_default="draft"
    )
    image_path: Mapped[str | None] = mapped_column(String(255))
    canvas_width: Mapped[int | None] = mapped_column(Integer)
    canvas_height: Mapped[int | None] = mapped_column(Integer)
    ai_score: Mapped[int | None] = mapped_column(SmallInteger)
    user_satisfaction: Mapped[int | None] = mapped_column(SmallInteger)
    regen_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    author: Mapped[User] = relationship(back_populates="memes")
    template: Mapped[Template | None] = relationship()
    layers: Mapped[list["Layer"]] = relationship(
        back_populates="meme",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Layer.z_index",
    )
    votes: Mapped[list["Vote"]] = relationship(back_populates="meme", passive_deletes=True)
    topics: Mapped[list["Topic"]] = relationship(secondary="meme_topics", passive_deletes=True)


class Layer(Base):
    __tablename__ = "layers"
    __table_args__ = (
        CheckConstraint(_in("layer_type", LAYER_TYPES), name="layer_type"),
        CheckConstraint("opacity >= 0 AND opacity <= 1", name="opacity"),
        Index("ix_layers_meme_id_z_index", "meme_id", "z_index"),
    )

    id: Mapped[uuid.UUID] = _pk()
    meme_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("memes.id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str | None] = mapped_column(String(64))
    z_index: Mapped[int] = mapped_column(Integer, nullable=False)
    layer_type: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[dict] = mapped_column(JsonB, nullable=False)
    opacity: Mapped[float] = mapped_column(REAL, nullable=False, default=1.0, server_default="1")
    visible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()

    meme: Mapped[Meme] = relationship(back_populates="layers")


# ----------------------------------------------------------------------------- social


class Topic(Base):
    __tablename__ = "topics"

    id: Mapped[uuid.UUID] = _pk()
    name: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    is_forbidden: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")


class MemeTopic(Base):
    __tablename__ = "meme_topics"

    meme_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("memes.id", ondelete="CASCADE"), primary_key=True
    )
    topic_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("topics.id", ondelete="CASCADE"), primary_key=True, index=True
    )


class Vote(Base):
    __tablename__ = "votes"
    __table_args__ = (
        UniqueConstraint("meme_id", "user_id", name="uq_votes_meme_id_user_id"),
        CheckConstraint("value IN (-1, 1)", name="value"),
    )

    id: Mapped[uuid.UUID] = _pk()
    meme_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("memes.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    value: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    created_at: Mapped[datetime] = _created_at()
    updated_at: Mapped[datetime] = _updated_at()

    meme: Mapped[Meme] = relationship(back_populates="votes")


# ----------------------------------------------------------------------------- achievements


class Achievement(Base):
    __tablename__ = "achievements"

    id: Mapped[uuid.UUID] = _pk()
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    threshold: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)


class UserAchievement(Base):
    __tablename__ = "user_achievements"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    achievement_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("achievements.id", ondelete="CASCADE"), primary_key=True
    )
    awarded_at: Mapped[datetime] = _created_at()

    user: Mapped[User] = relationship(back_populates="achievements")
    achievement: Mapped[Achievement] = relationship(lazy="joined")


# ----------------------------------------------------------------------------- moderation / ai


class ModerationLog(Base):
    __tablename__ = "moderation_log"
    __table_args__ = (CheckConstraint(_in("action", MODERATION_ACTIONS), name="action"),)

    id: Mapped[uuid.UUID] = _pk()
    meme_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("memes.id", ondelete="SET NULL"), index=True
    )
    target_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    # NULL — действие выполнила автоматическая AI-проверка
    admin_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(16), nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created_at()


class AISetting(Base):
    __tablename__ = "ai_settings"

    id: Mapped[uuid.UUID] = _pk()
    key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    value: Mapped[dict | list] = mapped_column(JsonB, nullable=False)
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = _updated_at()


class Complaint(Base):
    """Жалоба пользователя на мем — попадает в очередь модерации админ-панели."""

    __tablename__ = "complaints"
    __table_args__ = (
        UniqueConstraint("meme_id", "user_id", name="uq_complaints_meme_id_user_id"),
        CheckConstraint(_in("status", COMPLAINT_STATUSES), name="status"),
        Index("ix_complaints_meme_id_status", "meme_id", "status"),
    )

    id: Mapped[uuid.UUID] = _pk()
    meme_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("memes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reason: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="new", server_default="new"
    )
    created_at: Mapped[datetime] = _created_at()

    meme: Mapped["Meme"] = relationship()
    user: Mapped["User"] = relationship()


class UserSticker(Base):
    """Личный стикер пользователя: файл в uploads/stickers/<user_hex>/."""

    __tablename__ = "user_stickers"
    __table_args__ = (Index("ix_user_stickers_user_id", "user_id"),)

    id: Mapped[uuid.UUID] = _pk()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    path: Mapped[str] = mapped_column(String(255), nullable=False)
    is_deleted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    created_at: Mapped[datetime] = _created_at()

    user: Mapped[User] = relationship()
