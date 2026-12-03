from datetime import timedelta

from sqlalchemy import select

import security
from database import SessionLocal
from models import PasswordResetToken, Session, User
from tests.conftest import auth_header, register


def test_register_creates_user_and_logs_in(client):
    resp = register(client, email="New@Example.com")
    assert resp.status_code == 201
    body = resp.get_json()
    assert body["user"]["email"] == "new@example.com"
    assert body["user"]["role"] == "user"
    me = client.get("/users/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200 and me.get_json()["display_name"] == "Вася"
    user = SessionLocal().scalar(select(User))
    assert user.password_hash != "secret123"


def test_register_validation(client):
    assert register(client, email="bad").status_code == 400
    assert register(client, name="x" * 21).status_code == 400
    assert register(client, password="123").status_code == 400
    resp = client.post("/users/register", json={
        "email": "a@b.ru", "display_name": "A", "password1": "secret123", "password2": "other123"})
    assert resp.status_code == 400
    assert register(client, email=("a" * 60) + "@b.ru").status_code == 400  # > 64 символов


def test_register_duplicate_email(client):
    assert register(client).status_code == 201
    resp = register(client, email="USER@example.com")
    assert resp.status_code == 409
    assert "email" in resp.get_json()["errors"]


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


def test_change_password(client):
    h = auth_header(client)
    resp = client.post("/users/change-password", headers=h, json={
        "old_password": "wrong", "new_password1": "newpass1", "new_password2": "newpass1"})
    assert resp.status_code == 400
    resp = client.post("/users/change-password", headers=h, json={
        "old_password": "secret123", "new_password1": "newpass1", "new_password2": "newpass1"})
    assert resp.status_code == 204
    assert client.get("/users/me", headers=h).status_code == 200  # текущая сессия жива
    assert client.post("/users/login", json={"email": "user@example.com", "password": "newpass1"}).status_code == 200


def test_password_reset_flow(client, monkeypatch):
    from services import user_service

    sent = {}
    monkeypatch.setattr(user_service, "_send_reset_email", lambda email, link: sent.update(link=link))
    h = auth_header(client)
    assert client.post("/users/password-reset", json={"email": "nobody@example.com"}).status_code == 204
    assert "link" not in sent
    assert client.post("/users/password-reset", json={"email": "user@example.com"}).status_code == 204
    token = sent["link"].split("token=")[1]
    db = SessionLocal()
    rec = db.scalar(select(PasswordResetToken))
    assert rec.token_hash == security.hash_token(token) and rec.token_hash != token

    resp = client.post("/users/password-reset/confirm", json={"token": token, "password": "brandnew1"})
    assert resp.status_code == 204
    assert client.get("/users/me", headers=h).status_code == 401  # все сессии аннулированы
    again = client.post("/users/password-reset/confirm", json={"token": token, "password": "brandnew2"})
    assert again.status_code == 400  # токен одноразовый
    assert client.post("/users/login", json={"email": "user@example.com", "password": "brandnew1"}).status_code == 200


def test_expired_reset_token(client, monkeypatch):
    from services import user_service

    sent = {}
    monkeypatch.setattr(user_service, "_send_reset_email", lambda email, link: sent.update(link=link))
    register(client)
    client.post("/users/password-reset", json={"email": "user@example.com"})
    db = SessionLocal()
    rec = db.scalar(select(PasswordResetToken))
    rec.expires_at = security.utcnow() - timedelta(minutes=1)
    db.commit()
    token = sent["link"].split("token=")[1]
    assert client.post("/users/password-reset/confirm", json={"token": token, "password": "brandnew1"}).status_code == 400


def test_html_register_login_logout(client):
    resp = client.post("/register", data={
        "name": "Петя", "email": "petya@example.com", "password": "secret123",
        "password2": "secret123", "agree": "on"})
    assert resp.status_code == 302 and resp.headers["Location"].endswith("/projects")
    assert "Петя" in client.get("/projects").get_data(as_text=True)
    client.get("/logout")
    assert client.get("/projects").status_code == 302
    assert SessionLocal().scalar(select(Session)) is None
    resp = client.post("/login", data={"email": "petya@example.com", "password": "secret123"})
    assert resp.status_code == 302
    assert client.get("/profile").status_code == 200


def test_html_register_errors(client):
    resp = client.post("/register", data={
        "name": "", "email": "bad", "password": "1", "password2": "2"})
    html = resp.get_data(as_text=True)
    assert resp.status_code == 200
    assert "Некорректный e-mail" in html and "Нужно принять условия" in html


def test_profile_update_and_avatar(client):
    from tests.conftest import png_file

    client.post("/register", data={
        "name": "Петя", "email": "petya@example.com", "password": "secret123",
        "password2": "secret123", "agree": "on"})
    resp = client.post("/profile", data={"name": "Пётр", "avatar_file": png_file()},
                       content_type="multipart/form-data")
    assert resp.status_code == 302
    user = SessionLocal().scalar(select(User))
    assert user.display_name == "Пётр"
    assert user.avatar_path and user.avatar_path.endswith(".png")
    # не-картинка отклоняется
    import io
    client.post("/profile", data={"name": "Пётр", "avatar_file": (io.BytesIO(b"hello"), "x.png")},
                content_type="multipart/form-data")
    SessionLocal().expire_all()
    assert SessionLocal().scalar(select(User)).avatar_path == user.avatar_path
