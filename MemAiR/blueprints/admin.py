"""HTML-админпанель: дашборд, модерация, пользователи, шаблоны и настройки AI."""
from flask import Blueprint, flash, redirect, render_template, request, url_for

from database import SessionLocal
from models import Meme, Template, Topic, User
from services import ServiceError, admin_service, template_import_service
from utils.decorators import admin_required, load_current_user

bp = Blueprint("admin", __name__, url_prefix="/admin")


def _back(endpoint: str = "admin.dashboard"):
    return redirect(url_for(endpoint))


@bp.get("/")
@admin_required
def dashboard():
    return render_template(
        "admin_dashboard.html",
        user=load_current_user(),
        active="dashboard",
        **admin_service.dashboard(SessionLocal()),
    )


@bp.get("/moderation")
@admin_required
def moderation():
    return render_template(
        "admin_moderation.html",
        user=load_current_user(),
        active="moderation",
        **admin_service.moderation_page(SessionLocal()),
    )


@bp.get("/users")
@admin_required
def users():
    return render_template(
        "admin_users.html",
        user=load_current_user(),
        active="users",
        **admin_service.users_page(SessionLocal()),
    )


@bp.get("/templates")
@admin_required
def templates():
    return render_template(
        "admin_templates.html",
        user=load_current_user(),
        active="templates",
        **admin_service.templates_page(SessionLocal()),
    )


@bp.post("/templates/import")
@admin_required
def import_templates():
    db = SessionLocal()
    limit_raw = (request.form.get("limit") or "").strip()
    limit = int(limit_raw) if limit_raw.isdigit() else None
    try:
        summary = template_import_service.import_memegen(db, limit=limit)
    except ServiceError as err:
        flash(err.message)
    except Exception as err:  # сеть/парсинг — показываем причину админу
        flash(f"Ошибка импорта: {err}")
    else:
        flash(
            f"Импорт завершён: добавлено {summary['added']}, "
            f"пропущено {summary['skipped']}, ошибок {summary['errors']}"
        )
    return _back("admin.templates")


@bp.get("/ai")
@admin_required
def ai():
    return render_template(
        "admin_ai.html",
        user=load_current_user(),
        active="ai",
        **admin_service.ai_page(SessionLocal()),
    )


@bp.post("/memes/<uuid:meme_id>/moderate")
@admin_required
def moderate_meme(meme_id):
    db = SessionLocal()
    meme = db.get(Meme, meme_id)
    if meme is None:
        flash("Мем не найден")
        return _back("admin.moderation")
    try:
        admin_service.moderate_meme(
            db,
            load_current_user(),
            meme,
            request.form.get("action", ""),
            request.form.get("reason", "").strip() or None,
        )
    except ServiceError as err:
        flash(err.message)
    else:
        flash("Действие выполнено")
    return _back("admin.moderation")


@bp.get("/memes/<uuid:meme_id>/edit")
@admin_required
def edit_meme(meme_id):
    db = SessionLocal()
    meme = db.get(Meme, meme_id)
    if meme is None:
        flash("Мем не найден")
        return _back("admin.moderation")
    return render_template(
        "admin_meme_edit.html",
        user=load_current_user(),
        active="moderation",
        meme=meme,
    )


@bp.post("/memes/<uuid:meme_id>/edit")
@admin_required
def edit_meme_save(meme_id):
    db = SessionLocal()
    meme = db.get(Meme, meme_id)
    if meme is None:
        flash("Мем не найден")
        return _back("admin.moderation")
    admin_service.update_meme_admin(
        db,
        load_current_user(),
        meme,
        request.form.get("title", ""),
        request.form.get("description", ""),
    )
    flash("Мем обновлён")
    return _back("admin.moderation")


@bp.post("/users/<uuid:user_id>/block")
@admin_required
def set_user_block(user_id):
    db = SessionLocal()
    user = db.get(User, user_id)
    if user is None:
        flash("Пользователь не найден")
        return _back("admin.users")
    blocked = request.form.get("action") == "block"
    try:
        admin_service.set_user_blocked(
            db,
            load_current_user(),
            user,
            blocked,
            request.form.get("reason", "").strip() or None,
        )
    except ServiceError as err:
        flash(err.message)
    else:
        flash("Пользователь заблокирован" if blocked else "Пользователь разблокирован")
    return _back("admin.users")


@bp.post("/users/<uuid:user_id>/role")
@admin_required
def set_user_role(user_id):
    db = SessionLocal()
    user = db.get(User, user_id)
    if user is None:
        flash("Пользователь не найден")
        return _back("admin.users")
    try:
        admin_service.set_user_role(
            db, load_current_user(), user, request.form.get("role", "")
        )
    except ServiceError as err:
        flash(err.message)
    else:
        flash("Роль обновлена")
    return _back("admin.users")


@bp.post("/templates/<uuid:template_id>/delete")
@admin_required
def delete_template(template_id):
    db = SessionLocal()
    template = db.get(Template, template_id)
    if template is None:
        flash("Шаблон не найден")
        return _back("admin.templates")
    admin_service.delete_template_admin(db, load_current_user(), template)
    flash("Шаблон удалён")
    return _back("admin.templates")


@bp.post("/topics")
@admin_required
def add_topic():
    try:
        admin_service.add_topic(
            SessionLocal(), load_current_user(), request.form.get("name", "")
        )
    except ServiceError as err:
        flash(err.message)
    else:
        flash("Тема добавлена")
    return _back("admin.ai")


@bp.post("/topics/<uuid:topic_id>/toggle")
@admin_required
def toggle_topic(topic_id):
    db = SessionLocal()
    topic = db.get(Topic, topic_id)
    if topic is None:
        flash("Тема не найдена")
        return _back("admin.ai")
    admin_service.toggle_topic(db, load_current_user(), topic)
    flash("Статус темы изменён")
    return _back("admin.ai")


@bp.post("/topics/<uuid:topic_id>/delete")
@admin_required
def delete_topic(topic_id):
    db = SessionLocal()
    topic = db.get(Topic, topic_id)
    if topic is None:
        flash("Тема не найдена")
        return _back("admin.ai")
    admin_service.delete_topic(db, load_current_user(), topic)
    flash("Тема удалена")
    return _back("admin.ai")


@bp.post("/ai-settings")
@admin_required
def update_ai():
    db = SessionLocal()
    try:
        admin_service.update_ai_settings(
            db,
            load_current_user(),
            request.form.get("stop_words", ""),
            request.form.get("max_regenerations", ""),
        )
    except ServiceError as err:
        flash(err.message)
    else:
        flash("Настройки AI сохранены")
    return _back("admin.ai")
