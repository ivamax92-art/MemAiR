from sqlalchemy import select

from database import SessionLocal
from models import User
from tests.conftest import register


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
