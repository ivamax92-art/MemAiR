"""Роутер /users: регистрация, вход, выход, профиль, смена и сброс пароля."""
from flask import Blueprint, g, jsonify

from blueprints import body_json
from database import SessionLocal
from schemas import (
    ChangePasswordIn,
    LoginIn,
    PasswordResetConfirmIn,
    PasswordResetRequestIn,
    RegisterIn,
    UserOut,
    UserUpdateIn,
)
from services import user_service
from utils.decorators import current_token, login_required

bp = Blueprint("users_api", __name__, url_prefix="/users")


def _user_json(user):
    return UserOut.model_validate(user).model_dump(mode="json")


@bp.post("/register")
def register_user():
    data = RegisterIn.model_validate(body_json())
    db = SessionLocal()
    user = user_service.register(db, data)
    token = user_service.login_new_user(db, user)
    return jsonify({"user": _user_json(user), **token.model_dump()}), 201


@bp.post("/login")
def login_user():
    data = LoginIn.model_validate(body_json())
    token = user_service.login(SessionLocal(), data.email, data.password)
    return jsonify(token.model_dump())


@bp.post("/logout")
@login_required
def logout_user():
    user_service.logout(SessionLocal(), current_token())
    return "", 204


@bp.post("/change-password")
@login_required
def change_password():
    data = ChangePasswordIn.model_validate(body_json())
    user_service.change_password(SessionLocal(), g.current_user, data, g.current_session.id)
    return "", 204


@bp.post("/password-reset")
def request_reset():
    data = PasswordResetRequestIn.model_validate(body_json())
    user_service.request_password_reset(SessionLocal(), data.email)
    return "", 204


@bp.post("/password-reset/confirm")
def confirm_reset():
    data = PasswordResetConfirmIn.model_validate(body_json())
    user_service.reset_password(SessionLocal(), data.token, data.password)
    return "", 204


@bp.get("/me")
@login_required
def get_me():
    return jsonify(_user_json(g.current_user))


@bp.patch("/me")
@login_required
def update_me():
    data = UserUpdateIn.model_validate(body_json())
    user = user_service.update_profile(SessionLocal(), g.current_user, data)
    return jsonify(_user_json(user))
