from sqlalchemy import select

from database import SessionLocal
from models import Meme, Vote
from security import utcnow


def test_feed_and_projects_pages(client):
    client.post("/register", data={"name": "Петя", "email": "petya@example.com", "password": "secret123",
                                   "password2": "secret123", "agree": "on"})
    db = SessionLocal()
    from models import User
    user = db.scalar(select(User))
    meme = Meme(author_id=user.id, title="Тестовый мем", image_path="images/mem2.png", ai_score=90)
    db.add(meme)
    db.commit()
    meme_id = meme.id

    assert "Тестовый мем" in client.get("/projects").get_data(as_text=True)
    assert "Тестовый мем" not in client.get("/").get_data(as_text=True)  # ещё не опубликован
    assert client.post(f"/projects/{meme_id}/publish").status_code == 302
    assert "Тестовый мем" not in client.get("/").get_data(as_text=True)  # на модерации, не в ленте

    db = SessionLocal()
    meme = db.get(Meme, meme_id)
    assert meme.status == "on_moderation"  # публикация только через модерацию

    # администратор одобряет мем
    meme.status = "published"
    meme.published_at = utcnow()
    db.add(Vote(meme_id=meme_id, user_id=user.id, value=1))
    db.commit()
    feed = client.get("/?sort=popular").get_data(as_text=True)
    assert "Тестовый мем" in feed and "/static/images/mem2.png" in feed
    assert client.post(f"/projects/{meme.id}/delete").status_code == 302
    assert SessionLocal().scalar(select(Meme)) is None
