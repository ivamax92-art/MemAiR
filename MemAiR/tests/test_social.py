"""Лайки/дизлайки: постановка, смена, снятие и отображение в ленте."""
from sqlalchemy import select

from database import SessionLocal
from models import Meme, User
from security import utcnow
from tests.conftest import auth_header


def _published_meme(db, author_id, title="Мем для голосования"):
    meme = Meme(
        author_id=author_id,
        title=title,
        status="published",
        image_path="images/mem2.png",
        published_at=utcnow(),
    )
    db.add(meme)
    db.commit()
    return meme.id


def test_vote_lifecycle(client):
    h = auth_header(client, email="voter@example.com")
    db = SessionLocal()
    user = db.scalar(select(User).where(User.email == "voter@example.com"))
    meme_id = _published_meme(db, user.id)

    # лайк (голос за свой мем разрешён)
    resp = client.post(f"/social/memes/{meme_id}/vote", headers=h, json={"value": 1})
    assert resp.status_code == 200
    assert resp.get_json() == {"likes": 1, "dislikes": 0, "my_vote": 1}

    # смена на дизлайк
    resp = client.post(f"/social/memes/{meme_id}/vote", headers=h, json={"value": -1})
    assert resp.get_json() == {"likes": 0, "dislikes": 1, "my_vote": -1}

    # обратно лайк
    resp = client.post(f"/social/memes/{meme_id}/vote", headers=h, json={"value": 1})
    assert resp.get_json() == {"likes": 1, "dislikes": 0, "my_vote": 1}

    # снятие оценки
    resp = client.delete(f"/social/memes/{meme_id}/vote", headers=h)
    assert resp.status_code == 200
    assert resp.get_json() == {"likes": 0, "dislikes": 0, "my_vote": 0}

    # недопустимое значение
    assert client.post(f"/social/memes/{meme_id}/vote", headers=h, json={"value": 2}).status_code == 400


def test_vote_requires_login(app):
    db = SessionLocal()
    user = User(email="author@example.com", display_name="Автор", password_hash="x")
    db.add(user)
    db.commit()
    meme_id = _published_meme(db, user.id)

    anon = app.test_client()
    assert anon.post(f"/social/memes/{meme_id}/vote", json={"value": 1}).status_code == 401


def test_feed_shows_votes_and_active_state(client):
    # автор
    client.post("/register", data={"name": "Автор", "email": "a@example.com",
                                   "password": "secret123", "password2": "secret123", "agree": "on"})
    db = SessionLocal()
    author = db.scalar(select(User).where(User.email == "a@example.com"))
    meme_id = _published_meme(db, author.id, title="Мем в ленте")

    # голосующий (регистрация через HTML кладёт JWT в cookie-сессию)
    client.post("/register", data={"name": "Вотер", "email": "v@example.com",
                                   "password": "secret123", "password2": "secret123", "agree": "on"})
    resp = client.post(f"/social/memes/{meme_id}/vote", json={"value": 1})
    assert resp.status_code == 200, resp.get_json()

    html = client.get("/").get_data(as_text=True)
    assert "vote-btn active like" in html
    assert 'vote-count likes">1<' in html
