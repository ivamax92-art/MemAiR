import uuid

from database import SessionLocal
from models import Meme
from tests.conftest import auth_header
from tests.editor_helpers import TEXT_LAYER, upload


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
