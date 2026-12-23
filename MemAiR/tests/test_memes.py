from sqlalchemy import select

from database import SessionLocal
from models import Layer
from tests.conftest import auth_header
from tests.editor_helpers import TEXT_LAYER, upload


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


def test_submit_meme_for_moderation(client):
    h = auth_header(client, email="author@example.com")
    meme = client.post("/content/memes", headers=h, json={"title": "На проверку"}).get_json()

    resp = client.post(f"/content/memes/{meme['id']}/submit", headers=h)
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "on_moderation"

    other = auth_header(client, email="other@example.com")
    assert client.post(f"/content/memes/{meme['id']}/submit", headers=other).status_code == 403
    assert client.post(f"/content/memes/{meme['id']}/submit").status_code == 401
