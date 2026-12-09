"""Хранение мемов (проектов), слоёв редактора и шаблонов."""
import uuid

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session as DbSession
from sqlalchemy.orm import selectinload

from models import Complaint, Layer, Meme, Template, TemplateTextArea, User, Vote
from schemas import LayerIn, MemeIn, MemeUpdateIn, TemplateIn
from security import utcnow
from services import ServiceError, achievement_service
from utils import images

# ----------------------------------------------------------------------------- права


def _check_own_file(path: str | None, user: User, field: str) -> None:
    """Пользователь может ссылаться на свой загруженный файл или на статику проекта."""
    if path is None or not images.is_upload(path):
        if path is not None and (".." in path or path.startswith("/")):
            raise ServiceError("Некорректный путь к файлу", 400, field)
        return
    if images.owner_hex_from_path(path) != user.id.hex and not user.is_admin:
        raise ServiceError("Можно использовать только свой загруженный файл", 403, field)


def can_edit_meme(meme: Meme, user: User | None) -> bool:
    return user is not None and (meme.author_id == user.id or user.is_admin)


def _require_edit(meme: Meme, user: User) -> None:
    if not can_edit_meme(meme, user):
        raise ServiceError("Редактировать мем может только автор", 403)


def _delete_if_unreferenced(db: DbSession, path: str | None) -> None:
    """Удаляет файл с диска, только если на него больше не ссылается ни мем, ни шаблон, ни аватар."""
    if not images.is_upload(path):
        return
    for col in (Meme.image_path, Template.image_path, User.avatar_path):
        if db.scalar(select(func.count()).select_from(col.class_).where(col == path)):
            return
    images.delete_file(path)


# ----------------------------------------------------------------------------- мемы


def create_meme(db: DbSession, user: User, data: MemeIn) -> Meme:
    _check_own_file(data.image_path, user, "image_path")
    if data.template_id is not None and db.get(Template, data.template_id) is None:
        raise ServiceError("Шаблон не найден", 404, "template_id")
    meme = Meme(author_id=user.id, status="draft", **data.model_dump())
    db.add(meme)
    if data.template_id is not None:
        db.query(Template).filter(Template.id == data.template_id).update(
            {Template.popularity: Template.popularity + 1}
        )
    db.commit()
    return meme


def get_meme(db: DbSession, meme_id: uuid.UUID) -> Meme:
    meme = db.get(Meme, meme_id)
    if meme is None:
        raise ServiceError("Мем не найден", 404)
    return meme


def get_meme_for_edit(db: DbSession, meme_id: uuid.UUID, user: User) -> Meme:
    meme = get_meme(db, meme_id)
    _require_edit(meme, user)
    return meme


def update_meme(db: DbSession, meme: Meme, user: User, data: MemeUpdateIn) -> Meme:
    _require_edit(meme, user)
    changes = data.model_dump(exclude_unset=True)
    if "image_path" in changes:
        _check_own_file(changes["image_path"], user, "image_path")
    if "status" in changes:
        if changes["status"] is None:
            changes.pop("status")
        elif meme.status not in ("draft", "saved"):
            raise ServiceError("Статус опубликованного мема меняется через публикацию/модерацию", 409, "status")
    old_image = meme.image_path
    for key, value in changes.items():
        setattr(meme, key, value)
    db.commit()
    if old_image and old_image != meme.image_path:
        _delete_if_unreferenced(db, old_image)
    if meme.status in achievement_service.SAVED_STATUSES:
        achievement_service.award_if_needed(db, user)
    return meme


def delete_meme(db: DbSession, meme: Meme, user: User) -> None:
    _require_edit(meme, user)
    image_path = meme.image_path
    db.delete(meme)
    db.commit()
    _delete_if_unreferenced(db, image_path)


def list_my_memes(db: DbSession, user: User) -> list[Meme]:
    return list(
        db.scalars(
            select(Meme).where(Meme.author_id == user.id).order_by(Meme.updated_at.desc())
        )
    )


def count_my_memes(db: DbSession, user: User) -> int:
    return db.scalar(select(func.count()).select_from(Meme).where(Meme.author_id == user.id))


def submit_for_moderation(db: DbSession, meme: Meme, user: User) -> Meme:
    """Отправить мем на модерацию. В ленте он появится только после одобрения админом."""
    _require_edit(meme, user)
    if meme.status == "on_moderation":
        return meme
    meme.status = "on_moderation"
    db.commit()
    achievement_service.award_if_needed(db, user)
    return meme


def report_meme(db: DbSession, meme: Meme, user: User, reason: str | None = None) -> Complaint:
    """Жалоба на мем: добавляет запись и отправляет опубликованный мем на повторную проверку."""
    if meme.author_id == user.id:
        raise ServiceError("Нельзя пожаловаться на собственный мем", 400)
    existing = db.scalar(
        select(Complaint).where(Complaint.meme_id == meme.id, Complaint.user_id == user.id)
    )
    if existing is not None:
        raise ServiceError("Вы уже жаловались на этот мем", 409)
    complaint = Complaint(meme_id=meme.id, user_id=user.id, reason=reason)
    db.add(complaint)
    if meme.status == "published":
        meme.status = "on_moderation"
    db.commit()
    return complaint


def feed_rows(db: DbSession, sort: str = "fresh", limit: int = 50, offset: int = 0):
    """Опубликованные мемы с автором и числом лайков/дизлайков.

    Возвращает список кортежей (Meme, likes, dislikes).
    """
    likes = func.coalesce(func.sum(case((Vote.value == 1, 1), else_=0)), 0).label("likes")
    dislikes = func.coalesce(func.sum(case((Vote.value == -1, 1), else_=0)), 0).label("dislikes")
    stmt = (
        select(Meme, likes, dislikes)
        .outerjoin(Vote, Vote.meme_id == Meme.id)
        .where(Meme.status == "published")
        .group_by(Meme.id)
        .options(selectinload(Meme.author))
    )
    if sort == "popular":
        stmt = stmt.order_by(likes.desc(), Meme.published_at.desc())
    elif sort == "ai":
        stmt = stmt.order_by(func.coalesce(Meme.ai_score, -1).desc(), Meme.published_at.desc())
    else:
        stmt = stmt.order_by(Meme.published_at.desc().nulls_last(), Meme.created_at.desc())
    return list(db.execute(stmt.limit(limit).offset(offset)).all())


# ----------------------------------------------------------------------------- слои


def list_layers(db: DbSession, meme: Meme) -> list[Layer]:
    return list(meme.layers)


def add_layer(db: DbSession, meme: Meme, user: User, data: LayerIn) -> Layer:
    _require_edit(meme, user)
    layer = Layer(meme_id=meme.id, **data.model_dump())
    db.add(layer)
    meme.updated_at = utcnow()
    db.commit()
    return layer


def get_layer_for_edit(db: DbSession, layer_id: uuid.UUID, user: User) -> Layer:
    layer = db.get(Layer, layer_id)
    if layer is None:
        raise ServiceError("Слой не найден", 404)
    _require_edit(layer.meme, user)
    return layer


def update_layer(db: DbSession, layer: Layer, data: LayerIn) -> Layer:
    for key, value in data.model_dump().items():
        setattr(layer, key, value)
    layer.meme.updated_at = utcnow()
    db.commit()
    return layer


def delete_layer(db: DbSession, layer: Layer) -> None:
    layer.meme.updated_at = utcnow()
    db.delete(layer)
    db.commit()


def replace_layers(db: DbSession, meme: Meme, user: User, layers: list[LayerIn]) -> list[Layer]:
    """Сохраняет всё состояние редактора одним запросом (удобно для кнопки «Сохранить»)."""
    _require_edit(meme, user)
    meme.layers.clear()
    db.flush()
    for item in layers:
        meme.layers.append(Layer(**item.model_dump()))
    meme.updated_at = utcnow()
    db.commit()
    return list(meme.layers)


# ----------------------------------------------------------------------------- шаблоны


def list_templates(db: DbSession, q: str | None = None, user: User | None = None) -> list[Template]:
    """Системные шаблоны + собственные шаблоны пользователя."""
    stmt = select(Template).options(selectinload(Template.text_areas))
    if user is None:
        stmt = stmt.where(Template.owner_id.is_(None))
    elif not user.is_admin:
        stmt = stmt.where(or_(Template.owner_id.is_(None), Template.owner_id == user.id))
    if q:
        stmt = stmt.where(Template.name.ilike(f"%{q.strip()}%"))
    return list(db.scalars(stmt.order_by(Template.popularity.desc(), Template.name)))


def get_template(db: DbSession, template_id: uuid.UUID) -> Template:
    tpl = db.get(Template, template_id)
    if tpl is None:
        raise ServiceError("Шаблон не найден", 404)
    return tpl


def create_template(db: DbSession, user: User, data: TemplateIn) -> Template:
    _check_own_file(data.image_path, user, "image_path")
    tpl = Template(
        # шаблоны, созданные админом, считаются системными
        owner_id=None if user.is_admin else user.id,
        name=data.name,
        image_path=data.image_path,
        text_areas=[TemplateTextArea(**ta.model_dump()) for ta in data.text_areas],
    )
    db.add(tpl)
    db.commit()
    return tpl


def delete_template(db: DbSession, template: Template, user: User) -> None:
    if not (user.is_admin or template.owner_id == user.id):
        raise ServiceError("Удалить можно только свой шаблон", 403)
    image_path = template.image_path
    db.delete(template)
    db.commit()
    _delete_if_unreferenced(db, image_path)


def save_meme_as_template(db: DbSession, meme: Meme, user: User) -> Template:
    _require_edit(meme, user)
    image_path = meme.image_path or (meme.template.image_path if meme.template else None)
    if not image_path:
        raise ServiceError("У мема нет изображения-основы", 400, "image_path")
    areas = []
    for layer in meme.layers:
        if layer.layer_type != "text":
            continue
        c = layer.content or {}
        try:
            areas.append(
                TemplateTextArea(
                    x=float(c.get("x", 0)),
                    y=float(c.get("y", 0)),
                    width=float(c.get("width") or 100),
                    height=float(c.get("height") or 40),
                    font=c.get("font"),
                    font_size=int(c["font_size"]) if c.get("font_size") else None,
                    color=c.get("color"),
                    z_index=layer.z_index,
                )
            )
        except (TypeError, ValueError):
            continue
    tpl = Template(
        owner_id=user.id,
        name=(meme.title or "Мой шаблон")[:50],
        image_path=image_path,
        text_areas=areas,
    )
    db.add(tpl)
    db.commit()
    return tpl
