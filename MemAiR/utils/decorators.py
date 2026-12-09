"""Определение текущего пользователя и декораторы @login_required / @admin_required.

Токен берётся из заголовка ``Authorization: Bearer <jwt>`` (API) или из cookie-сессии
Flask (HTML-страницы: после входа JWT кладётся в ``session["token"]``).
"""
from functools import wraps

from flask import g, jsonify, redirect, request, session, url_for

from database import SessionLocal
from services import user_service


def _is_api_request() -> bool:
    return request.path.startswith(("/users", "/content", "/files", "/social", "/api")) or request.is_json


def current_token() -> str | None:
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip() or None
    return session.get("token")


def load_current_user():
    """Кэширует пользователя в g на время запроса. Возвращает User или None."""
    if "current_user" in g:
        return g.current_user
    g.current_user = None
    g.current_session = None
    token = current_token()
    if token:
        resolved = user_service.resolve_token(SessionLocal(), token)
        if resolved:
            g.current_user, g.current_session = resolved
        elif session.get("token") == token:
            session.pop("token", None)  # протухшая/отозванная сессия
    return g.current_user


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if load_current_user() is None:
            if _is_api_request():
                return jsonify({"error": "Требуется авторизация"}), 401
            return redirect(url_for("login", next=request.path))
        return f(*args, **kwargs)

    return wrapper


def admin_required(f):
    @wraps(f)
    @login_required
    def wrapper(*args, **kwargs):
        if not g.current_user.is_admin:
            if _is_api_request():
                return jsonify({"error": "Недостаточно прав"}), 403
            return redirect(url_for("feed"))
        return f(*args, **kwargs)

    return wrapper
