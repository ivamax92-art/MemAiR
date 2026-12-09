"""Роутер /social: оценка мемов (лайк/дизлайк)."""
import uuid

from flask import Blueprint, g, jsonify

from blueprints import body_json
from database import SessionLocal
from schemas import VoteIn
from services import content_service, social_service
from utils.decorators import login_required

bp = Blueprint("social_api", __name__, url_prefix="/social")


@bp.post("/memes/<uuid:meme_id>/vote")
@login_required
def vote_meme(meme_id: uuid.UUID):
    data = VoteIn.model_validate(body_json())
    db = SessionLocal()
    meme = content_service.get_meme(db, meme_id)
    return jsonify(social_service.vote(db, meme, g.current_user, data.value))


@bp.delete("/memes/<uuid:meme_id>/vote")
@login_required
def unvote_meme(meme_id: uuid.UUID):
    db = SessionLocal()
    meme = content_service.get_meme(db, meme_id)
    return jsonify(social_service.unvote(db, meme, g.current_user))
