"""JSON API (по документу проектирования): /users, /content, /files."""
from flask import jsonify
from pydantic import ValidationError

from services import ServiceError


def register_blueprints(app):
    from blueprints.admin import bp as admin_bp
    from blueprints.content import bp as content_bp
    from blueprints.files import bp as files_bp
    from blueprints.social import bp as social_bp
    from blueprints.users import bp as users_bp

    app.register_blueprint(users_bp)
    app.register_blueprint(content_bp)
    app.register_blueprint(files_bp)
    app.register_blueprint(social_bp)
    app.register_blueprint(admin_bp)

    @app.errorhandler(ServiceError)
    def _service_error(err: ServiceError):
        return jsonify(err.to_dict()), err.status

    @app.errorhandler(ValidationError)
    def _validation_error(err: ValidationError):
        return jsonify({"error": "Некорректные данные", "errors": validation_errors(err)}), 400


def validation_errors(err: ValidationError) -> dict[str, str]:
    """Pydantic ValidationError -> {поле: сообщение}."""
    result = {}
    for e in err.errors():
        field = ".".join(str(p) for p in e["loc"]) or "__all__"
        msg = e["msg"]
        if msg.startswith("Value error, "):
            msg = msg[len("Value error, "):]
        result.setdefault(field, msg)
    return result


def body_json() -> dict:
    from flask import request

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ServiceError("Ожидается JSON-объект в теле запроса", 400)
    return data
