"""Хранение мемов, слоёв, шаблонов и файлов."""
import io
import uuid

from sqlalchemy import select

from database import SessionLocal
from models import Layer, Meme, Vote
from security import utcnow
from tests.conftest import auth_header, png_file

TEXT_LAYER = {"name": "Слой 1", "layer_type": "text", "z_index": 1,
              "content": {"text": "Привет", "x": 10, "y": 20, "width": 200, "height": 50,
                          "font": "Impact", "font_size": 40, "color": "#FFFFFF"}}


def upload(client, h, kind="meme"):
    resp = client.post("/files", headers=h, data={"file": png_file(), "kind": kind},
                       content_type="multipart/form-data")
    assert resp.status_code == 201, resp.get_json()
    return resp.get_json()["path"]


def test_meme_crud_and_layers(client):
    h = auth_header(client)
    path = upload(client, h)
    resp = client.post("/content/memes", headers=h, json={
        "title": "Мой мем", "canvas_width": 800, "canvas_height": 600, "image_path": path})
    assert resp.status_code == 201
    meme = resp.get_json()
    assert meme["status"] == "draft" and meme["image_path"] == path

    layer = client.post(f"/content/memes/{meme['id']}/layers", headers=h, json=TEXT_LAYER)
    assert layer.status_code == 201
    lid = layer.get_json()["id"]
    upd = client.put(f"/content/layers/{lid}", headers=h, json={**TEXT_LAYER, "opacity": 0.5})
    assert upd.get_json()["opacity"] == 0.5
    assert client.put(f"/content/layers/{lid}", headers=h, json={**TEXT_LAYER, "opacity": 2}).status_code == 400
    assert client.put(f"/content/layers/{lid}", headers=h, json={**TEXT_LAYER, "layer_type": "video"}).status_code == 400

    # сохранить всё состояние редактора разом
    layers = [{**TEXT_LAYER, "z_index": i} for i in range(3)]
    resp = client.put(f"/content/memes/{meme['id']}/layers", headers=h, json=layers)
    assert resp.status_code == 200 and len(resp.get_json()) == 3
    got = client.get(f"/content/memes/{meme['id']}/layers").get_json()
    assert [x["z_index"] for x in got] == [0, 1, 2]
    assert got[0]["content"]["text"] == "Привет"

    resp = client.patch(f"/content/memes/{meme['id']}", headers=h, json={"title": "Новое", "status": "saved"})
    assert resp.get_json()["title"] == "Новое" and resp.get_json()["status"] == "saved"
    assert client.patch(f"/content/memes/{meme['id']}", headers=h, json={"status": "published"}).status_code == 400

    assert len(client.get("/content/memes", headers=h).get_json()) == 1
    assert client.delete(f"/content/memes/{meme['id']}", headers=h).status_code == 204
    assert SessionLocal().scalar(select(Layer)) is None  # каскадное удаление слоёв
    assert client.get(f"/files/{path}").status_code == 404  # файл удалён с диска


def test_only_author_can_edit(client):
    h1 = auth_header(client, email="a@example.com")
    h2 = auth_header(client, email="b@example.com")
    meme = client.post("/content/memes", headers=h1, json={"title": "A"}).get_json()
    assert client.get(f"/content/memes/{meme['id']}").status_code == 200  # виден всем по ссылке
    assert client.patch(f"/content/memes/{meme['id']}", headers=h2, json={"title": "B"}).status_code == 403
    assert client.delete(f"/content/memes/{meme['id']}", headers=h2).status_code == 403
    assert client.post(f"/content/memes/{meme['id']}/layers", headers=h2, json=TEXT_LAYER).status_code == 403
    assert client.post("/content/memes", json={"title": "x"}).status_code == 401
    # нельзя прикрепить чужой файл
    other_path = upload(client, h1)
    assert client.post("/content/memes", headers=h2, json={"image_path": other_path}).status_code == 403


def test_templates(client):
    h = auth_header(client)
    path = upload(client, h, kind="template")
    resp = client.post("/content/templates", headers=h, json={
        "name": "Друзья", "image_path": path,
        "text_areas": [{"x": 0, "y": 0, "width": 100, "height": 30, "font": "Impact", "font_size": 30, "color": "#fff"}]})
    assert resp.status_code == 201
    tpl = resp.get_json()
    assert len(tpl["text_areas"]) == 1
    assert client.get("/content/templates?q=друз", headers=h).get_json()[0]["id"] == tpl["id"]
    assert client.get("/content/templates").get_json() == []  # гостю видны только системные

    meme = client.post("/content/memes", headers=h, json={"template_id": tpl["id"]}).get_json()
    assert meme["template_id"] == tpl["id"]
    assert client.get(f"/content/templates/{tpl['id']}").get_json()["popularity"] == 1

    h2 = auth_header(client, email="b@example.com")
    assert client.delete(f"/content/templates/{tpl['id']}", headers=h2).status_code == 403
    assert client.delete(f"/content/templates/{tpl['id']}", headers=h).status_code == 204
    db = SessionLocal()
    assert db.get(Meme, uuid.UUID(meme["id"])).template_id is None  # ON DELETE SET NULL


def test_save_meme_as_template_keeps_shared_file(client):
    h = auth_header(client)
    path = upload(client, h)
    meme = client.post("/content/memes", headers=h, json={"title": "Основа", "image_path": path}).get_json()
    client.post(f"/content/memes/{meme['id']}/layers", headers=h, json=TEXT_LAYER)
    tpl = client.post(f"/content/memes/{meme['id']}/save-as-template", headers=h).get_json()
    assert tpl["image_path"] == path and len(tpl["text_areas"]) == 1
    client.delete(f"/content/memes/{meme['id']}", headers=h)
    assert client.get(f"/files/{path}").status_code == 200  # файл ещё нужен шаблону


def test_file_validation(client):
    h = auth_header(client)
    bad = client.post("/files", headers=h, data={"file": (io.BytesIO(b"GIF89a...."), "x.gif")},
                      content_type="multipart/form-data")
    assert bad.status_code == 415
    assert client.get("/files/../app.py").status_code == 404
    path = upload(client, h)
    h2 = auth_header(client, email="b@example.com")
    assert client.delete(f"/files/{path}", headers=h2).status_code == 403
    assert client.delete(f"/files/{path}", headers=h).status_code == 204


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


def test_submit_meme_for_moderation(client):
    h = auth_header(client, email="author@example.com")
    meme = client.post("/content/memes", headers=h, json={"title": "На проверку"}).get_json()

    resp = client.post(f"/content/memes/{meme['id']}/submit", headers=h)
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "on_moderation"

    other = auth_header(client, email="other@example.com")
    assert client.post(f"/content/memes/{meme['id']}/submit", headers=other).status_code == 403
    assert client.post(f"/content/memes/{meme['id']}/submit").status_code == 401
