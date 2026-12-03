"""Первичное наполнение БД. Скрипт идемпотентный — можно запускать повторно.

    python seed.py          # администратор, достижения, запрещённые темы, настройки AI
    python seed.py --demo   # + демо-мемы для ленты (картинки из static/images)

Администратор создаётся из переменных окружения ADMIN_EMAIL / ADMIN_PASSWORD
(если они не заданы — администратор не создаётся).
"""
import os
import secrets
import sys
from datetime import timedelta

from sqlalchemy import select

import security
from database import SessionLocal
from models import Achievement, AISetting, Meme, Topic, User

ACHIEVEMENTS = [
    (5, "Мемодел", "Создано 5 мемов"),
    (10, "Мемолог", "Создано 10 мемов"),
    (15, "Мемотворец", "Создано 15 мемов"),
    (20, "Мемомастер", "Создано 20 мемов"),
    (25, "Легенда мемов", "Создано 25 мемов"),
]

# Запрещённые темы из спецификации требований
FORBIDDEN_TOPICS = ["Расизм", "Нацизм", "Пропаганда"]

AI_SETTINGS = {
    "stop_words": [],
    "max_regenerations": 5,
}

DEMO_AUTHORS = [
    ("demo-max@memair.local", "Максим Иванов"),
    ("demo-sergey@memair.local", "Сергей Чекмасов"),
    ("demo-artem@memair.local", "Артем Ефимов"),
]
DEMO_MEMES = [
    (0, "Кот в костюме", 70, "images/mem1.webp"),
    (1, "Команда MemAIr", 100, "images/mem2.png"),
    (2, "Мем про Шрека", 87, "images/mem3.gif"),
]


def seed_base(db):
    for threshold, name, desc in ACHIEVEMENTS:
        if not db.scalar(select(Achievement).where(Achievement.threshold == threshold)):
            db.add(Achievement(threshold=threshold, name=name, description=desc))

    for name in FORBIDDEN_TOPICS:
        if not db.scalar(select(Topic).where(Topic.name == name)):
            db.add(Topic(name=name, is_forbidden=True))

    for key, value in AI_SETTINGS.items():
        if not db.scalar(select(AISetting).where(AISetting.key == key)):
            db.add(AISetting(key=key, value=value))

    email = os.environ.get("ADMIN_EMAIL", "").strip().lower()
    password = os.environ.get("ADMIN_PASSWORD", "")
    if email and password:
        admin = db.scalar(select(User).where(User.email == email))
        if admin is None:
            db.add(User(email=email, display_name="Администратор", role="admin",
                        password_hash=security.hash_password(password)))
            print(f"Создан администратор {email}")
        elif admin.role != "admin":
            admin.role = "admin"
            print(f"Пользователю {email} выдана роль admin")
    db.commit()


def seed_demo(db):
    authors = []
    for email, name in DEMO_AUTHORS:
        user = db.scalar(select(User).where(User.email == email))
        if user is None:
            # пароль случайный: демо-аккаунты не предназначены для входа
            user = User(email=email, display_name=name,
                        password_hash=security.hash_password(secrets.token_urlsafe(16)))
            db.add(user)
            db.flush()
        authors.append(user)

    now = security.utcnow()
    for i, (author_idx, title, score, image) in enumerate(DEMO_MEMES):
        exists = db.scalar(select(Meme).where(Meme.image_path == image, Meme.title == title))
        if exists is None:
            db.add(Meme(author_id=authors[author_idx].id, title=title, status="published",
                        ai_score=score, image_path=image,
                        published_at=now - timedelta(minutes=len(DEMO_MEMES) - i)))
    db.commit()


if __name__ == "__main__":
    session = SessionLocal()
    try:
        seed_base(session)
        if "--demo" in sys.argv:
            seed_demo(session)
            print("Демо-данные добавлены")
        print("Seed выполнен")
    finally:
        SessionLocal.remove()
