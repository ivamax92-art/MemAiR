"""Импорт шаблонов-картинок из memegen.link (без реальной сети)."""
import os

from sqlalchemy import select

from config import Config
from database import SessionLocal
from models import Template
from services import template_import_service
from tests.conftest import PNG_1x1

MEMEGEN_JSON = [
    {
        "id": "aag",
        "name": "Ancient Aliens Guy",
        "lines": 2,
        "blank": "https://api.memegen.link/images/aag.jpg",
        "_self": "https://api.memegen.link/templates/aag",
    },
    {
        "id": "ds",
        "name": "Distracted Boyfriend",
        "lines": 2,
        "blank": "https://api.memegen.link/images/ds.jpg",
        "_self": "https://api.memegen.link/templates/ds",
    },
]


class _FakeResponse:
    def __init__(self, json_data=None, content=b"", status_code=200):
        self._json = json_data
        self.content = content
        self.status_code = status_code

    def json(self):
        return self._json

    def raise_for_status(self):
        return None


def _fake_get(url, **kwargs):
    if url.startswith(template_import_service.MEMEGEN_TEMPLATES_URL):
        return _FakeResponse(json_data=MEMEGEN_JSON)
    if url.startswith(template_import_service.GITHUB_TREE_URL):
        return _FakeResponse(json_data={"tree": []})
    return _FakeResponse(content=PNG_1x1)


def _patch(monkeypatch):
    monkeypatch.setattr(template_import_service.requests, "get", _fake_get)
    monkeypatch.setattr(template_import_service.time, "sleep", lambda *_: None)


def test_import_creates_system_templates_and_is_idempotent(client, monkeypatch):
    _patch(monkeypatch)
    db = SessionLocal()

    summary = template_import_service.import_memegen(db)
    assert summary["added"] == 2
    assert summary["errors"] == 0

    rows = db.scalars(select(Template)).all()
    assert len(rows) == 2
    assert all(t.owner_id is None for t in rows)
    assert {t.source_url for t in rows} == {item["_self"] for item in MEMEGEN_JSON}
    for t in rows:
        assert t.image_path.startswith(f"{Config.UPLOAD_SUBDIR}/templates/_system/")
        assert os.path.isfile(os.path.join(Config.STATIC_FOLDER, *t.image_path.split("/")))

    # повторный импорт не создаёт дублей
    again = template_import_service.import_memegen(db)
    assert again["added"] == 0 and again["skipped"] == 2
    assert len(db.scalars(select(Template)).all()) == 2


def test_import_limit_and_api(client, monkeypatch):
    _patch(monkeypatch)
    db = SessionLocal()

    summary = template_import_service.import_memegen(db, limit=1)
    assert summary["added"] == 1

    data = client.get("/content/templates").get_json()
    assert len(data) == 1
    assert data[0]["image_path"].startswith(f"{Config.UPLOAD_SUBDIR}/templates/_system/")


def test_admin_import_requires_admin(client):
    resp = client.post("/admin/templates/import", data={"limit": "1"})
    assert resp.status_code == 302  # гость перенаправляется на /login
