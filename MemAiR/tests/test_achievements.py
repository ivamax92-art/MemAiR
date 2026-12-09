"""Достижения за сохранённые мемы (5/10/20) и отображение в профиле."""
from sqlalchemy import select

from database import SessionLocal
from models import Achievement, Meme, User, UserAchievement
from services import achievement_service
from tests.conftest import auth_header


def _add_achievements(db, thresholds=(5, 10, 20)):
    for threshold in thresholds:
        db.add(Achievement(threshold=threshold, name=f"Достижение {threshold}"))
    db.commit()


def _add_memes(db, user, count, status):
    for i in range(count):
        db.add(Meme(author_id=user.id, title=f"{status}-{i}", status=status))
    db.commit()


def test_counts_only_saved_memes(client):
    auth_header(client, email="author@example.com")
    db = SessionLocal()
    user = db.scalar(select(User).where(User.email == "author@example.com"))
    _add_achievements(db)

    _add_memes(db, user, 5, status="draft")
    assert achievement_service.count_memes(db, user) == 0
    assert achievement_service.award_if_needed(db, user) == []

    _add_memes(db, user, 5, status="saved")
    assert achievement_service.count_memes(db, user) == 5
    awarded = achievement_service.award_if_needed(db, user)
    assert {a.threshold for a in awarded} == {5}

    # повторный вызов ничего не выдаёт
    assert achievement_service.award_if_needed(db, user) == []

    _add_memes(db, user, 5, status="published")
    awarded = achievement_service.award_if_needed(db, user)
    assert {a.threshold for a in awarded} == {10}


def test_badge_awarded_when_saving_via_api(client):
    h = auth_header(client, email="saver@example.com")
    db = SessionLocal()
    _add_achievements(db)

    for i in range(5):
        meme = client.post("/content/memes", headers=h, json={"title": f"Мем {i}"}).get_json()
        resp = client.patch(f"/content/memes/{meme['id']}", headers=h, json={"status": "saved"})
        assert resp.status_code == 200

    db = SessionLocal()
    user = db.scalar(select(User).where(User.email == "saver@example.com"))
    earned = db.scalars(select(UserAchievement).where(UserAchievement.user_id == user.id)).all()
    assert len(earned) == 1


def test_profile_shows_milestones(client):
    h = auth_header(client, email="prof@example.com")
    db = SessionLocal()
    user = db.scalar(select(User).where(User.email == "prof@example.com"))
    _add_achievements(db)
    _add_memes(db, user, 5, status="saved")

    html = client.get("/profile", headers=h).get_data(as_text=True)
    assert "Достижения" in html
    assert "Сохранённых мемов: 5" in html
    assert "За 5 мемов" in html      # 5 — получено
    assert "5/10" in html            # 10 — прогресс
    assert "5/20" in html            # 20 — прогресс
