from sqlalchemy import select

from database import SessionLocal
from models import User
from tests.conftest import auth_header, register


def test_login_logout(client):
    register(client)
    bad = client.post("/users/login", json={"email": "user@example.com", "password": "wrong"})
    assert bad.status_code == 401
    ok = client.post("/users/login", json={"email": "user@example.com", "password": "secret123"})
    assert ok.status_code == 200
    h = {"Authorization": f"Bearer {ok.get_json()['access_token']}"}
    assert client.get("/users/me", headers=h).status_code == 200
    assert client.post("/users/logout", headers=h).status_code == 204
    assert client.get("/users/me", headers=h).status_code == 401  # сессия удалена


def test_blocked_user_cannot_login_and_sessions_die(client):
    h = auth_header(client)
    db = SessionLocal()
    user = db.scalar(select(User))
    user.is_blocked = True
    db.commit()
    assert client.get("/users/me", headers=h).status_code == 401
    resp = client.post("/users/login", json={"email": "user@example.com", "password": "secret123"})
    assert resp.status_code == 403
