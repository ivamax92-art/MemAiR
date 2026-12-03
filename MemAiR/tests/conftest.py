"""Тесты работают с отдельной БД PostgreSQL (по умолчанию memair_test на том же сервере).

    docker compose up -d db
    pytest
"""
import io
import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(ROOT, ".env"))
_base_url = os.environ.get("DATABASE_URL", "postgresql+psycopg://memair:memair@localhost:5432/memair")
TEST_DB_URL = os.environ.get("TEST_DATABASE_URL") or _base_url.rsplit("/", 1)[0] + "/memair_test"
os.environ["DATABASE_URL"] = TEST_DB_URL


def _ensure_database():
    from sqlalchemy import create_engine, text

    server_url, dbname = TEST_DB_URL.rsplit("/", 1)
    eng = create_engine(server_url + "/postgres", isolation_level="AUTOCOMMIT")
    with eng.connect() as conn:
        if not conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": dbname}):
            conn.execute(text(f'CREATE DATABASE "{dbname}"'))
    eng.dispose()


_ensure_database()

from sqlalchemy import text  # noqa: E402

import models  # noqa: E402,F401
from database import Base, SessionLocal, engine  # noqa: E402


@pytest.fixture(autouse=True)
def clean_db():
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS pgcrypto"))
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    SessionLocal.remove()


@pytest.fixture
def app(tmp_path, monkeypatch):
    from config import Config

    # загрузки в тестах пишем во временную папку внутри static/, чтобы не мусорить
    monkeypatch.setattr(Config, "UPLOAD_SUBDIR", "uploads_test")
    monkeypatch.setattr(Config, "UPLOAD_FOLDER", os.path.join(Config.STATIC_FOLDER, "uploads_test"))
    from app import app as flask_app

    flask_app.config.update(TESTING=True)
    yield flask_app
    import shutil

    shutil.rmtree(Config.UPLOAD_FOLDER, ignore_errors=True)


@pytest.fixture
def client(app):
    return app.test_client()


def register(client, email="user@example.com", name="Вася", password="secret123"):
    return client.post("/users/register", json={
        "email": email, "display_name": name, "password1": password, "password2": password,
    })


def auth_header(client, **kw):
    resp = register(client, **kw)
    assert resp.status_code == 201, resp.get_json()
    return {"Authorization": f"Bearer {resp.get_json()['access_token']}"}


PNG_1x1 = bytes.fromhex(
    "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
    "0000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082"
)


def png_file(name="a.png"):
    return (io.BytesIO(PNG_1x1), name)
