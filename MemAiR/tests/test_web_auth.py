from sqlalchemy import select

from database import SessionLocal
from models import Session, User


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
