"""Логика админ-панели: статистика, модерация, пользователи, шаблоны, AI."""
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session as DbSession
from sqlalchemy.orm import selectinload

from models import AISetting, Complaint, Meme, ModerationLog, Template, Topic, User
from security import utcnow
from services import ServiceError, content_service, user_service

MEME_ACTIONS = ("approve", "reject", "delete", "edit")
USER_ROLES = ("user", "admin")


def _count(db: DbSession, model, *conditions) -> int:
    stmt = select(func.count()).select_from(model)
    for condition in conditions:
        stmt = stmt.where(condition)
    return db.scalar(stmt) or 0


def _log(db: DbSession, admin: User, action: str, *, meme_id=None,
         target_user_id=None, reason: str | None = None) -> None:
    db.add(
        ModerationLog(
            admin_id=admin.id,
            action=action,
            meme_id=meme_id,
            target_user_id=target_user_id,
            reason=reason,
        )
    )


def _resolve_complaints(db: DbSession, meme_id) -> None:
    db.execute(
        update(Complaint)
        .where(Complaint.meme_id == meme_id, Complaint.status == "new")
        .values(status="resolved")
    )


def _log_view(db: DbSession, row: ModerationLog) -> dict:
    admin = db.get(User, row.admin_id) if row.admin_id else None
    target = db.get(User, row.target_user_id) if row.target_user_id else None
    meme = db.get(Meme, row.meme_id) if row.meme_id else None
    return {
        "action": row.action,
        "reason": row.reason,
        "created_at": row.created_at,
        "admin_name": admin.display_name if admin else "Система",
        "target_email": target.email if target else None,
        "meme_title": meme.title if meme else None,
    }


def stats(db: DbSession) -> dict:
    return {
        "users": _count(db, User),
        "memes": _count(db, Meme),
        "published": _count(db, Meme, Meme.status == "published"),
        "moderation": _count(db, Meme, Meme.status == "on_moderation"),
        "blocked": _count(db, User, User.is_blocked.is_(True)),
        "complaints": _count(db, Complaint, Complaint.status == "new"),
    }


def moderation_queue(db: DbSession, limit: int = 200) -> list[dict]:
    reported = select(Complaint.meme_id).where(Complaint.status == "new")
    complaint_count = (
        select(func.count(Complaint.id))
        .where(Complaint.meme_id == Meme.id, Complaint.status == "new")
        .correlate(Meme)
        .scalar_subquery()
    )
    rows = db.execute(
        select(Meme, complaint_count.label("complaints"))
        .options(selectinload(Meme.author))
        .where(or_(Meme.status == "on_moderation", Meme.id.in_(reported)))
        .order_by(Meme.updated_at.desc())
        .limit(limit)
    ).all()
    return [{"meme": meme, "complaints": complaints or 0} for meme, complaints in rows]


def user_rows(db: DbSession, limit: int = 200) -> list[dict]:
    meme_count = (
        select(func.count(Meme.id))
        .where(Meme.author_id == User.id)
        .correlate(User)
        .scalar_subquery()
    )
    rows = db.execute(
        select(User, meme_count.label("memes"))
        .order_by(User.created_at.desc())
        .limit(limit)
    ).all()
    return [{"user": user, "memes": memes or 0} for user, memes in rows]


def template_rows(db: DbSession) -> list[Template]:
    return list(
        db.scalars(
            select(Template)
            .options(selectinload(Template.owner))
            .order_by(Template.popularity.desc(), Template.created_at.desc())
            .limit(200)
        )
    )


def logs(db: DbSession, limit: int = 50) -> list[dict]:
    return [
        _log_view(db, row)
        for row in db.scalars(
            select(ModerationLog).order_by(ModerationLog.created_at.desc()).limit(limit)
        )
    ]


def _setting(db: DbSession, key: str, default):
    row = db.scalar(select(AISetting).where(AISetting.key == key))
    return default if row is None else row.value


def dashboard(db: DbSession) -> dict:
    return {
        "stats": stats(db),
        "queue": moderation_queue(db, limit=10),
        "logs": logs(db, limit=15),
    }


def moderation_page(db: DbSession) -> dict:
    return {
        "stats": stats(db),
        "queue": moderation_queue(db),
        "users": user_rows(db, limit=10),
        "logs": logs(db, limit=20),
    }


def users_page(db: DbSession) -> dict:
    return {"stats": stats(db), "users": user_rows(db)}


def templates_page(db: DbSession) -> dict:
    return {"stats": stats(db), "templates": template_rows(db)}


def ai_page(db: DbSession) -> dict:
    stop_words = _setting(db, "stop_words", [])
    if not isinstance(stop_words, list):
        stop_words = []
    return {
        "stats": stats(db),
        "stop_words": stop_words,
        "max_regenerations": _setting(db, "max_regenerations", 5),
        "topics": list(db.scalars(select(Topic).order_by(Topic.name))),
    }


def moderate_meme(db: DbSession, admin: User, meme: Meme, action: str,
                  reason: str | None = None) -> None:
    if action not in MEME_ACTIONS:
        raise ServiceError("Неизвестное действие модерации", 400)

    if action == "delete":
        title = meme.title or "без названия"
        author = meme.author.email if meme.author else "неизвестен"
        content_service.delete_meme(db, meme, admin)
        _log(db, admin, "delete", reason=reason or f"Удалён мем «{title}» ({author})")
        db.commit()
        return

    if action == "approve":
        meme.status = "published"
        if meme.published_at is None:
            meme.published_at = utcnow()
        _resolve_complaints(db, meme.id)
        _log(db, admin, "approve", meme_id=meme.id, reason=reason)
    else:
        meme.status = "rejected"
        _resolve_complaints(db, meme.id)
        _log(db, admin, "reject", meme_id=meme.id, reason=reason)
    db.commit()


def update_meme_admin(db: DbSession, admin: User, meme: Meme, title: str | None,
                      description: str | None) -> None:
    meme.title = (title or "").strip() or None
    meme.description = (description or "").strip() or None
    _log(db, admin, "edit", meme_id=meme.id, reason="Изменены название/описание мема")
    db.commit()


def set_user_blocked(db: DbSession, admin: User, user: User, blocked: bool,
                     reason: str | None = None) -> None:
    if user.id == admin.id:
        raise ServiceError("Нельзя заблокировать самого себя", 400)
    user.is_blocked = blocked
    if blocked:
        user_service.revoke_all_sessions(db, user.id)
    _log(db, admin, "block" if blocked else "unblock",
         target_user_id=user.id, reason=reason)
    db.commit()


def set_user_role(db: DbSession, admin: User, user: User, role: str) -> None:
    if role not in USER_ROLES:
        raise ServiceError("Неизвестная роль", 400)
    if user.id == admin.id and role != "admin":
        raise ServiceError("Нельзя снять права администратора с самого себя", 400)
    user.role = role
    _log(db, admin, "edit", target_user_id=user.id, reason=f"Роль изменена: {role}")
    db.commit()


def delete_template_admin(db: DbSession, admin: User, template: Template) -> None:
    name = template.name
    content_service.delete_template(db, template, admin)
    _log(db, admin, "delete", reason=f"Удалён шаблон «{name}»")
    db.commit()


def add_topic(db: DbSession, admin: User, name: str) -> None:
    name = (name or "").strip()
    if not name:
        raise ServiceError("Название темы не может быть пустым", 400)
    if db.scalar(select(Topic).where(func.lower(Topic.name) == name.lower())):
        raise ServiceError("Такая тема уже есть", 409)
    db.add(Topic(name=name, is_forbidden=True))
    db.commit()


def toggle_topic(db: DbSession, admin: User, topic: Topic) -> None:
    topic.is_forbidden = not topic.is_forbidden
    db.commit()


def delete_topic(db: DbSession, admin: User, topic: Topic) -> None:
    db.delete(topic)
    db.commit()


def _upsert_setting(db: DbSession, admin: User, key: str, value) -> None:
    setting = db.scalar(select(AISetting).where(AISetting.key == key))
    if setting is None:
        db.add(AISetting(key=key, value=value, updated_by=admin.id))
    else:
        setting.value = value
        setting.updated_by = admin.id


def update_ai_settings(db: DbSession, admin: User, stop_words: str,
                       max_regenerations) -> None:
    try:
        max_regenerations = int(max_regenerations)
    except (TypeError, ValueError):
        raise ServiceError("Максимум регенераций должен быть числом", 400)
    if not 1 <= max_regenerations <= 100:
        raise ServiceError("Максимум регенераций — от 1 до 100", 400)

    words = [w.strip() for w in (stop_words or "").replace("\n", ",").split(",")]
    words = [w for w in words if w]

    _upsert_setting(db, admin, "stop_words", words)
    _upsert_setting(db, admin, "max_regenerations", max_regenerations)
    db.commit()
