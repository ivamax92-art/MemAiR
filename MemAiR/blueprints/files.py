"""Роутер /files: загрузка, получение и удаление файлов (PNG/JPEG до 20 МБ)."""
import os

from flask import Blueprint, g, jsonify, request, send_file, url_for
from sqlalchemy import func, select

from database import SessionLocal
from models import Meme, Template, User
from schemas import FileOut
from services import ServiceError
from utils import images
from utils.decorators import login_required

bp = Blueprint("files_api", __name__, url_prefix="/files")


@bp.post("")
@login_required
def upload_file():
    file = request.files.get("file")
    if file is None:
        raise ServiceError("Не передан файл (поле file)", 400, "file")
    kind = request.form.get("kind", "meme")
    path = images.save_upload(file, kind, g.current_user.id)
    out = FileOut(path=path, url=url_for("static", filename=path))
    return jsonify(out.model_dump()), 201


@bp.get("/<path:path>")
def download_file(path: str):
    full = images.resolve_upload_path(path)
    if not os.path.isfile(full):
        raise ServiceError("Файл не найден", 404)
    return send_file(full)


@bp.delete("/<path:path>")
@login_required
def delete_file_endpoint(path: str):
    user = g.current_user
    if not images.is_upload(path):
        raise ServiceError("Файл не найден", 404)
    if images.owner_hex_from_path(path) != user.id.hex and not user.is_admin:
        raise ServiceError("Удалить файл может только владелец", 403)
    db = SessionLocal()
    for col in (Meme.image_path, Template.image_path, User.avatar_path):
        if db.scalar(select(func.count()).select_from(col.class_).where(col == path)):
            raise ServiceError("Файл используется (мем, шаблон или аватар)", 409)
    images.delete_file(path)
    return "", 204
