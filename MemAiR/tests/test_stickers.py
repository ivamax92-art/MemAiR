"""Личные стикеры: загрузка с уменьшением, список и мягкое удаление."""
import io
import os

from PIL import Image
from sqlalchemy import select

from config import Config
from database import SessionLocal
from models import Layer, Meme, User
from tests.conftest import auth_header


def _noise_png(width=1600, height=1600):
    raw = os.urandom(width * height * 3)
    img = Image.frombytes("RGB", (width, height), raw)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


def _upload(client, headers, fileobj=None):
    return client.post(
        "/api/stickers",
        headers=headers,
        data={"file": (fileobj or _noise_png(), "sticker.png")},
        content_type="multipart/form-data",
    )


def _abs_path(rel_path):
    return os.path.join(Config.STATIC_FOLDER, *rel_path.split("/"))


def test_upload_resizes_and_compresses(client):
    h = auth_header(client, email="sticker@example.com")
    resp = _upload(client, h)
    assert resp.status_code == 201, resp.get_json()
    item = resp.get_json()

    assert item["path"].startswith(f"{Config.UPLOAD_SUBDIR}/stickers/")
    full = _abs_path(item["path"])
    assert os.path.isfile(full)
    assert os.path.getsize(full) <= Config.STICKER_MAX_BYTES
    with Image.open(full) as img:
        assert max(img.size) <= Config.STICKER_MAX_DIMENSION

    data = client.get("/api/stickers", headers=h).get_json()
    assert any(s["id"] == item["id"] and s["url"] == item["url"] for s in data["mine"])
    assert len(data["global"]) >= 1

    guest = client.get("/api/stickers").get_json()
    assert guest["mine"] == []
    assert len(guest["global"]) >= 1


def test_delete_only_owner_and_removes_file(client):
    h1 = auth_header(client, email="owner@example.com")
    h2 = auth_header(client, email="other@example.com")
    item = _upload(client, h1).get_json()
    full = _abs_path(item["path"])

    # чужой не может удалить
    assert client.delete(f"/api/stickers/{item['id']}", headers=h2).status_code == 404

    # владелец удаляет неиспользуемый стикер — файл пропадает
    assert client.delete(f"/api/stickers/{item['id']}", headers=h1).status_code == 204
    assert not os.path.isfile(full)
    mine = client.get("/api/stickers", headers=h1).get_json()["mine"]
    assert all(s["id"] != item["id"] for s in mine)


def test_used_sticker_is_soft_deleted(client):
    h = auth_header(client, email="used@example.com")
    item = _upload(client, h).get_json()
    full = _abs_path(item["path"])

    db = SessionLocal()
    user = db.scalar(select(User).where(User.email == "used@example.com"))
    meme = Meme(author_id=user.id, title="Проект со стикером")
    db.add(meme)
    db.flush()
    db.add(Layer(meme_id=meme.id, z_index=0, layer_type="sticker", content={"src": item["url"]}))
    db.commit()

    assert client.delete(f"/api/stickers/{item['id']}", headers=h).status_code == 204

    mine = client.get("/api/stickers", headers=h).get_json()["mine"]
    assert all(s["id"] != item["id"] for s in mine)
    assert os.path.isfile(full)  # файл оставлен, чтобы не ломать проект
