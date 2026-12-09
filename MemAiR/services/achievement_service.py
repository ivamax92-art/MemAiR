"""Выдача достижений за созданные мемы и данные для профиля."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from models import Achievement, Meme, User, UserAchievement

# В достижения идут только сохранённые/отправленные/опубликованные мемы, черновики — нет.
SAVED_STATUSES = ("saved", "on_moderation", "published", "rejected")
PROFILE_MILESTONES = (5, 10, 20)
_DEFAULT_NAMES = {5: "Мемодел", 10: "Мемолог", 20: "Мемомастер"}


def count_memes(db: DbSession, user: User) -> int:
    """Количество мемов пользователя, которые уже сохранены (не черновики)."""
    return db.scalar(
        select(func.count())
        .select_from(Meme)
        .where(Meme.author_id == user.id, Meme.status.in_(SAVED_STATUSES))
    ) or 0


def _earned_thresholds(db: DbSession, user: User) -> set[int]:
    return set(
        db.scalars(
            select(Achievement.threshold)
            .join(UserAchievement, UserAchievement.achievement_id == Achievement.id)
            .where(UserAchievement.user_id == user.id)
        )
    )


def award_if_needed(db: DbSession, user: User) -> list[Achievement]:
    """Выдаёт все достижения, порог которых уже достигнут. Идемпотентно."""
    count = count_memes(db, user)
    if count <= 0:
        return []
    earned = _earned_thresholds(db, user)
    eligible = db.scalars(
        select(Achievement)
        .where(Achievement.threshold <= count)
        .order_by(Achievement.threshold)
    )
    awarded = []
    for achievement in eligible:
        if achievement.threshold not in earned:
            db.add(UserAchievement(user_id=user.id, achievement_id=achievement.id))
            awarded.append(achievement)
    if awarded:
        db.commit()
    return awarded


def profile_badges(db: DbSession, user: User, milestones=PROFILE_MILESTONES):
    """Данные для блока достижений в профиле: список бейджей и общий счётчик мемов."""
    count = count_memes(db, user)
    earned = _earned_thresholds(db, user)
    saved = {a.threshold: a for a in db.scalars(
        select(Achievement).where(Achievement.threshold.in_(milestones))
    )}
    badges = []
    for threshold in milestones:
        achievement = saved.get(threshold)
        badges.append({
            "threshold": threshold,
            "name": achievement.name if achievement else _DEFAULT_NAMES.get(threshold, f"{threshold} мемов"),
            "earned": threshold in earned or count >= threshold,
            "progress": min(count, threshold),
            "count": count,
        })
    return badges, count
