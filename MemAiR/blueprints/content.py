"""Роутер /content: шаблоны, мемы (проекты) и их слои."""
import uuid

from flask import Blueprint, g, jsonify, request
from pydantic import TypeAdapter

from blueprints import body_json
from database import SessionLocal
from schemas import LayerIn, LayerOut, MemeIn, MemeOut, MemeUpdateIn, TemplateIn, TemplateOut
from services import ServiceError
from services import content_service as svc
from utils.decorators import load_current_user, login_required

bp = Blueprint("content_api", __name__, url_prefix="/content")

_layers_in = TypeAdapter(list[LayerIn])


def _out(schema, obj):
    return schema.model_validate(obj).model_dump(mode="json")


def _many(schema, objs):
    return [_out(schema, o) for o in objs]


# ----------------------------------------------------------------------------- шаблоны


@bp.get("/templates")
def list_templates():
    templates = svc.list_templates(SessionLocal(), request.args.get("q"), load_current_user())
    return jsonify(_many(TemplateOut, templates))


@bp.post("/templates")
@login_required
def create_template():
    data = TemplateIn.model_validate(body_json())
    return jsonify(_out(TemplateOut, svc.create_template(SessionLocal(), g.current_user, data))), 201


@bp.get("/templates/<uuid:template_id>")
def get_template(template_id: uuid.UUID):
    return jsonify(_out(TemplateOut, svc.get_template(SessionLocal(), template_id)))


@bp.delete("/templates/<uuid:template_id>")
@login_required
def delete_template(template_id: uuid.UUID):
    db = SessionLocal()
    svc.delete_template(db, svc.get_template(db, template_id), g.current_user)
    return "", 204


# ----------------------------------------------------------------------------- мемы


@bp.get("/memes")
@login_required
def list_my_memes():
    return jsonify(_many(MemeOut, svc.list_my_memes(SessionLocal(), g.current_user)))


@bp.post("/memes")
@login_required
def create_meme():
    data = MemeIn.model_validate(body_json())
    return jsonify(_out(MemeOut, svc.create_meme(SessionLocal(), g.current_user, data))), 201


@bp.get("/memes/<uuid:meme_id>")
def get_meme(meme_id: uuid.UUID):
    # Мем доступен всем по ссылке (спецификация); редактировать может только автор
    return jsonify(_out(MemeOut, svc.get_meme(SessionLocal(), meme_id)))


@bp.patch("/memes/<uuid:meme_id>")
@login_required
def update_meme(meme_id: uuid.UUID):
    data = MemeUpdateIn.model_validate(body_json())
    db = SessionLocal()
    meme = svc.update_meme(db, svc.get_meme(db, meme_id), g.current_user, data)
    return jsonify(_out(MemeOut, meme))


@bp.delete("/memes/<uuid:meme_id>")
@login_required
def delete_meme(meme_id: uuid.UUID):
    db = SessionLocal()
    svc.delete_meme(db, svc.get_meme(db, meme_id), g.current_user)
    return "", 204


@bp.post("/memes/<uuid:meme_id>/save-as-template")
@login_required
def save_as_template(meme_id: uuid.UUID):
    db = SessionLocal()
    tpl = svc.save_meme_as_template(db, svc.get_meme(db, meme_id), g.current_user)
    return jsonify(_out(TemplateOut, tpl)), 201


@bp.post("/memes/<uuid:meme_id>/submit")
@login_required
def submit_for_moderation(meme_id: uuid.UUID):
    db = SessionLocal()
    meme = svc.submit_for_moderation(db, svc.get_meme(db, meme_id), g.current_user)
    return jsonify(_out(MemeOut, meme))


# ----------------------------------------------------------------------------- слои


@bp.get("/memes/<uuid:meme_id>/layers")
def list_layers(meme_id: uuid.UUID):
    db = SessionLocal()
    return jsonify(_many(LayerOut, svc.list_layers(db, svc.get_meme(db, meme_id))))


@bp.post("/memes/<uuid:meme_id>/layers")
@login_required
def create_layer(meme_id: uuid.UUID):
    data = LayerIn.model_validate(body_json())
    db = SessionLocal()
    layer = svc.add_layer(db, svc.get_meme(db, meme_id), g.current_user, data)
    return jsonify(_out(LayerOut, layer)), 201


@bp.put("/memes/<uuid:meme_id>/layers")
@login_required
def replace_layers(meme_id: uuid.UUID):
    """Расширение к документу: сохранить все слои редактора одним запросом."""
    payload = request.get_json(silent=True)
    if not isinstance(payload, list):
        raise ServiceError("Ожидается JSON-массив слоёв", 400)
    data = _layers_in.validate_python(payload)
    db = SessionLocal()
    layers = svc.replace_layers(db, svc.get_meme(db, meme_id), g.current_user, data)
    return jsonify(_many(LayerOut, layers))


@bp.put("/layers/<uuid:layer_id>")
@login_required
def update_layer(layer_id: uuid.UUID):
    data = LayerIn.model_validate(body_json())
    db = SessionLocal()
    layer = svc.update_layer(db, svc.get_layer_for_edit(db, layer_id, g.current_user), data)
    return jsonify(_out(LayerOut, layer))


@bp.delete("/layers/<uuid:layer_id>")
@login_required
def delete_layer(layer_id: uuid.UUID):
    db = SessionLocal()
    svc.delete_layer(db, svc.get_layer_for_edit(db, layer_id, g.current_user))
    return "", 204
