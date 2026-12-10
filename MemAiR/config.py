"""Настройки приложения. Значения берутся из переменных окружения (или файла .env)."""
import os
from datetime import timedelta

from dotenv import load_dotenv

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))


def _int(name, default):
    return int(os.environ.get(name, default))


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "change-me-in-production")

    # PostgreSQL. Формат: postgresql+psycopg://user:password@host:port/dbname
    DATABASE_URL = os.environ.get(
        "DATABASE_URL", "postgresql+psycopg://memair:memair@localhost:5432/memair"
    )
    
    # --- GigaChat ---
    GIGACHAT_CREDENTIALS = os.environ.get("GIGACHAT_CREDENTIALS", "")
    GIGACHAT_MODEL = os.environ.get("GIGACHAT_MODEL", "GigaChat-3-Ultra")
    GIGACHAT_SCOPE = os.environ.get("GIGACHAT_SCOPE", "GIGACHAT_API_PERS")
    GIGACHAT_BASE_URL = "https://api.giga.chat/v1"

    # JWT
    JWT_SECRET = os.environ.get("JWT_SECRET", SECRET_KEY)
    JWT_ALGORITHM = "HS256"
    JWT_TTL = timedelta(hours=_int("JWT_TTL_HOURS", 24 * 7))

    PASSWORD_RESET_TTL = timedelta(minutes=_int("PASSWORD_RESET_TTL_MINUTES", 60))

    # Файлы: храним на диске в static/uploads, в БД — только путь относительно static/
    STATIC_FOLDER = os.path.join(BASE_DIR, "static")
    UPLOAD_SUBDIR = "uploads"
    UPLOAD_FOLDER = os.path.join(STATIC_FOLDER, UPLOAD_SUBDIR)
    MAX_UPLOAD_BYTES = 20 * 1024 * 1024  # 20 МБ (ограничение из спецификации)
    MAX_CONTENT_LENGTH = MAX_UPLOAD_BYTES + 1024 * 1024  # запас на поля формы

    # Стикеры: при загрузке картинка автоматически уменьшается до этих пределов
    STICKER_MAX_DIMENSION = 512  # длинная сторона, px
    STICKER_MAX_BYTES = 2 * 1024 * 1024  # целевой размер файла, 2 МБ

    # Почта для сброса пароля. Если MAIL_SERVER не задан — ссылка пишется в лог.
    MAIL_SERVER = os.environ.get("MAIL_SERVER", "")
    MAIL_PORT = _int("MAIL_PORT", 587)
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME", "")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD", "")
    MAIL_USE_TLS = os.environ.get("MAIL_USE_TLS", "1") == "1"
    MAIL_FROM = os.environ.get("MAIL_FROM", MAIL_USERNAME or "noreply@memair.local")
    PUBLIC_BASE_URL = os.environ.get("PUBLIC_BASE_URL", "http://localhost:5001")
