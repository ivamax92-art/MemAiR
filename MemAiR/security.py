"""Хэширование паролей, выпуск и проверка JWT, хэширование одноразовых токенов."""
import hashlib
import secrets
import uuid
from datetime import datetime, timezone

import jwt
from werkzeug.security import check_password_hash, generate_password_hash

from config import Config


def hash_password(password: str) -> str:
    return generate_password_hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    return check_password_hash(password_hash, password)


def hash_token(token: str) -> str:
    """Токены (jti, токен сброса пароля) храним в БД только в виде sha256."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_reset_token() -> str:
    return secrets.token_urlsafe(32)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def create_access_token(user_id: uuid.UUID) -> tuple[str, str, datetime]:
    """Возвращает (jwt, jti, expires_at)."""
    now = utcnow()
    expires_at = now + Config.JWT_TTL
    jti = uuid.uuid4().hex
    payload = {"sub": str(user_id), "jti": jti, "iat": now, "exp": expires_at}
    token = jwt.encode(payload, Config.JWT_SECRET, algorithm=Config.JWT_ALGORITHM)
    return token, jti, expires_at


def decode_access_token(token: str) -> dict | None:
    """Возвращает payload или None, если токен невалиден/просрочен."""
    try:
        payload = jwt.decode(token, Config.JWT_SECRET, algorithms=[Config.JWT_ALGORITHM])
    except jwt.PyJWTError:
        return None
    if "sub" not in payload or "jti" not in payload:
        return None
    return payload
