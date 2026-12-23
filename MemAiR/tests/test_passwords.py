from datetime import timedelta

from sqlalchemy import select

import security
from database import SessionLocal
from models import PasswordResetToken
from tests.conftest import auth_header, register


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
