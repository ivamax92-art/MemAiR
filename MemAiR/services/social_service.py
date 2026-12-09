"""Оценки мемов (лайк/дизлайк): постановка, смена, снятие и подсчёт."""
import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session as DbSession

from models import Meme, User, Vote
from services import ServiceError

VOTE_VALUES = (-1, 1)


def _counts(db: DbSession, meme_id: uuid.UUID) -> tuple[int, int]:
    likes = db.scalar(
        select(func.count()).select_from(Vote).where(Vote.meme_id == meme_id, Vote.value == 1)
    ) or 0
    dislikes = db.scalar(
        select(func.count()).select_from(Vote).where(Vote.meme_id == meme_id, Vote.value == -1)
    ) or 0
    return likes, dislikes


def _result(db: DbSession, meme_id: uuid.UUID, my_vote: int) -> dict:
    likes, dislikes = _counts(db, meme_id)
    return {"likes": likes, "dislikes": dislikes, "my_vote": my_vote}


def get_vote(db: DbSession, meme_id: uuid.UUID, user_id: uuid.UUID) -> Vote | None:
    return db.scalar(select(Vote).where(Vote.meme_id == meme_id, Vote.user_id == user_id))


def vote(db: DbSession, meme: Meme, user: User, value: int) -> dict:
    """Поставить или изменить оценку (upsert по паре meme_id/user_id)."""
    if value not in VOTE_VALUES:
        raise ServiceError("Оценка должна быть 1 или -1", 400, "value")
    current = get_vote(db, meme.id, user.id)
    if current is None:
        db.add(Vote(meme_id=meme.id, user_id=user.id, value=value))
    else:
        current.value = value
    db.commit()
    return _result(db, meme.id, value)


def unvote(db: DbSession, meme: Meme, user: User) -> dict:
    """Снять оценку пользователя с мема."""
    db.execute(delete(Vote).where(Vote.meme_id == meme.id, Vote.user_id == user.id))
    db.commit()
    return _result(db, meme.id, 0)


def my_votes(db: DbSession, user: User | None, meme_ids) -> dict:
    """Карта {meme_id: value} для текущего пользователя — для подсветки кнопок."""
    if user is None:
        return {}
    ids = list(meme_ids)
    if not ids:
        return {}
    rows = db.execute(
        select(Vote.meme_id, Vote.value).where(
            Vote.user_id == user.id, Vote.meme_id.in_(ids)
        )
    ).all()
    return {meme_id: value for meme_id, value in rows}
