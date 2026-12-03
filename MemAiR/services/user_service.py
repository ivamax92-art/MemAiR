"""Регистрация, вход/выход (JWT + таблица sessions), профиль, смена и сброс пароля."""
import logging
import smtplib
import uuid
from email.message import EmailMessage

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DbSession

import security
from config import Config
from models import PasswordResetToken, Session, User
from schemas import (
    ChangePasswordIn,
    RegisterIn,
    TokenOut,
    UserUpdateIn,
)
from services import ServiceError
from utils import images

log = logging.getLogger(__name__)


def get_by_email(db: DbSession, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email.lower()))


def register(db: DbSession, data: RegisterIn) -> User:
    if get_by_email(db, data.email):
        raise ServiceError("Этот e-mail уже зарегистрирован", 409, "email")
    user = User(
        email=data.email,
        display_name=data.display_name,
        password_hash=security.hash_password(data.password1),
        role="user",
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:  # гонка двух одновременных регистраций
        db.rollback()
        raise ServiceError("Этот e-mail уже зарегистрирован", 409, "email")
    return user


def _open_session(db: DbSession, user: User) -> TokenOut:
    token, jti, expires_at = security.create_access_token(user.id)
    db.add(Session(user_id=user.id, token_hash=security.hash_token(jti), expires_at=expires_at))
    # попутно чистим просроченные сессии пользователя
    db.execute(
        delete(Session).where(Session.user_id == user.id, Session.expires_at < security.utcnow())
    )
    db.commit()
    return TokenOut(access_token=token)


def login(db: DbSession, email: str, password: str) -> TokenOut:
    user = get_by_email(db, email)
    if user is None or not security.verify_password(user.password_hash, password):
        raise ServiceError("Неверный e-mail или пароль", 401)
    if user.is_blocked:
        raise ServiceError("Аккаунт заблокирован", 403)
    return _open_session(db, user)


def login_new_user(db: DbSession, user: User) -> TokenOut:
    """Автоматический вход сразу после регистрации."""
    return _open_session(db, user)


def resolve_token(db: DbSession, token: str) -> tuple[User, Session] | None:
    """Проверяет JWT + наличие живой серверной сессии + что пользователь не заблокирован."""
    payload = security.decode_access_token(token)
    if payload is None:
        return None
    sess = db.scalar(select(Session).where(Session.token_hash == security.hash_token(payload["jti"])))
    if sess is None or sess.expires_at < security.utcnow():
        return None
    try:
        user_id = uuid.UUID(payload["sub"])
    except ValueError:
        return None
    if sess.user_id != user_id:
        return None
    user = db.get(User, user_id)
    if user is None or user.is_blocked:
        return None
    return user, sess


def logout(db: DbSession, token: str) -> None:
    payload = security.decode_access_token(token)
    if payload is None:
        return
    db.execute(delete(Session).where(Session.token_hash == security.hash_token(payload["jti"])))
    db.commit()


def revoke_all_sessions(db: DbSession, user_id: uuid.UUID, except_session_id: uuid.UUID | None = None):
    stmt = delete(Session).where(Session.user_id == user_id)
    if except_session_id is not None:
        stmt = stmt.where(Session.id != except_session_id)
    db.execute(stmt)


def change_password(db: DbSession, user: User, data: ChangePasswordIn, current_session_id=None) -> None:
    if not security.verify_password(user.password_hash, data.old_password):
        raise ServiceError("Неверный текущий пароль", 400, "old_password")
    user.password_hash = security.hash_password(data.new_password1)
    revoke_all_sessions(db, user.id, except_session_id=current_session_id)
    db.commit()


def update_profile(db: DbSession, user: User, data: UserUpdateIn) -> User:
    changes = data.model_dump(exclude_unset=True)
    if "display_name" in changes and changes["display_name"] is not None:
        user.display_name = changes["display_name"]
    if "avatar_path" in changes:
        new_path = changes["avatar_path"]
        if new_path is not None and images.owner_hex_from_path(new_path) != user.id.hex:
            raise ServiceError("Можно использовать только свой загруженный файл", 403, "avatar_path")
        old_path = user.avatar_path
        user.avatar_path = new_path
        if old_path and old_path != new_path:
            images.delete_file(old_path)
    db.commit()
    return user


def set_avatar_file(db: DbSession, user: User, file_storage) -> User:
    new_path = images.save_upload(file_storage, "avatar", user.id)
    old_path = user.avatar_path
    user.avatar_path = new_path
    db.commit()
    if old_path:
        images.delete_file(old_path)
    return user


# ----------------------------------------------------------------------------- password reset


def _send_reset_email(email: str, link: str) -> None:
    if not Config.MAIL_SERVER:
        log.warning("MAIL_SERVER не настроен. Ссылка для сброса пароля %s: %s", email, link)
        return
    msg = EmailMessage()
    msg["Subject"] = "MemAiR: восстановление пароля"
    msg["From"] = Config.MAIL_FROM
    msg["To"] = email
    msg.set_content(
        "Вы запросили сброс пароля в MemAiR.\n"
        f"Перейдите по ссылке, чтобы задать новый пароль: {link}\n\n"
        "Если вы этого не делали — просто проигнорируйте письмо."
    )
    with smtplib.SMTP(Config.MAIL_SERVER, Config.MAIL_PORT, timeout=10) as smtp:
        if Config.MAIL_USE_TLS:
            smtp.starttls()
        if Config.MAIL_USERNAME:
            smtp.login(Config.MAIL_USERNAME, Config.MAIL_PASSWORD)
        smtp.send_message(msg)


def request_password_reset(db: DbSession, email: str) -> None:
    """Ничего не сообщает о существовании email (защита от перебора)."""
    user = get_by_email(db, email)
    if user is None or user.is_blocked:
        return
    token = security.new_reset_token()
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=security.hash_token(token),
            expires_at=security.utcnow() + Config.PASSWORD_RESET_TTL,
        )
    )
    db.commit()
    link = f"{Config.PUBLIC_BASE_URL.rstrip('/')}/reset-password?token={token}"
    try:
        _send_reset_email(user.email, link)
    except Exception:  # письмо не ушло — токен в БД всё равно есть
        log.exception("Не удалось отправить письмо для сброса пароля")


def reset_password(db: DbSession, token: str, new_password: str) -> None:
    rec = db.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == security.hash_token(token))
    )
    if rec is None or rec.used or rec.expires_at < security.utcnow():
        raise ServiceError("Ссылка недействительна или устарела", 400, "token")
    user = db.get(User, rec.user_id)
    user.password_hash = security.hash_password(new_password)
    rec.used = True
    revoke_all_sessions(db, user.id)
    db.commit()
