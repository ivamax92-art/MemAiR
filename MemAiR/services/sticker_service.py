"""Личные стикеры пользователя: загрузка, список и мягкое удаление."""
import uuid

from flask import url_for
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from models import Layer, User, UserSticker
from services import ServiceError
from utils import images


def _url(path: str) -> str:
    return url_for("static", filename=path)


def _public(sticker: UserSticker) -> dict:
    return {"id": str(sticker.id), "url": _url(sticker.path), "path": sticker.path}


def list_mine(db: DbSession, user: User | None) -> list[dict]:
    if user is None:
        return []
    rows = db.scalars(
        select(UserSticker)
        .where(UserSticker.user_id == user.id, UserSticker.is_deleted.is_(False))
        .order_by(UserSticker.created_at.desc())
    )
    return [_public(sticker) for sticker in rows]


def create_sticker(db: DbSession, user: User, file_storage) -> dict:
    path = images.save_upload(file_storage, "sticker", user.id)
    sticker = UserSticker(user_id=user.id, path=path)
    db.add(sticker)
    db.commit()
    return _public(sticker)


def _is_used(db: DbSession, path: str) -> bool:
    """Стикер считается используемым, если на него ссылается слой какого-либо мема."""
    url = _url(path)
    for content in db.scalars(select(Layer.content).where(Layer.layer_type == "sticker")):
        if isinstance(content, dict) and content.get("src") in (path, url):
            return True
    return False


def delete_sticker(db: DbSession, user: User, sticker_id: uuid.UUID) -> None:
    """Мягкое удаление: если стикер уже стоит в проекте — файл оставляем,
    иначе удаляем с диска."""
    sticker = db.get(UserSticker, sticker_id)
    if sticker is None or sticker.user_id != user.id:
        raise ServiceError("Стикер не найден", 404)
    if sticker.is_deleted:
        return
    if _is_used(db, sticker.path):
        sticker.is_deleted = True
    else:
        images.delete_file(sticker.path)
        db.delete(sticker)
    db.commit()
