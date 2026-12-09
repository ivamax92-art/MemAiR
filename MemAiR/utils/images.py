"""Работа с файлами: валидация загрузок (PNG/JPEG до 20 МБ) и хранение на диске.

В БД хранится путь относительно папки static/, например
``uploads/memes/<user_id>/<random>.png`` — его можно сразу отдать в
``url_for('static', filename=path)``. id владельца в пути позволяет
проверять права на удаление без отдельной таблицы файлов.
"""
import hashlib
import io
import os
import uuid

from PIL import Image, ImageOps

from config import Config
from services import ServiceError

ALLOWED_KINDS = ("avatar", "template", "meme", "export", "sticker")
_SIGNATURES = {
    b"\x89PNG\r\n\x1a\n": ".png",
    b"\xff\xd8\xff": ".jpg",
}


def detect_extension(head: bytes) -> str | None:
    for sig, ext in _SIGNATURES.items():
        if head.startswith(sig):
            return ext
    return None


def validate_upload(data: bytes) -> str:
    """Проверяет содержимое файла и возвращает расширение. Бросает ServiceError."""
    if not data:
        raise ServiceError("Файл пустой", 400, "file")
    if len(data) > Config.MAX_UPLOAD_BYTES:
        raise ServiceError("Файл больше 20 МБ", 413, "file")
    ext = detect_extension(data[:8])
    if ext is None:
        raise ServiceError("Допустимы только изображения PNG и JPEG", 415, "file")
    return ext


def process_sticker(data: bytes, ext: str) -> bytes:
    """Уменьшает и сжимает картинку стикера: длинная сторона <= STICKER_MAX_DIMENSION,
    итоговый файл <= STICKER_MAX_BYTES. Прозрачность PNG сохраняется."""
    try:
        image = Image.open(io.BytesIO(data))
        image.load()
    except Exception:
        raise ServiceError("Не удалось прочитать изображение", 400, "file")

    image = ImageOps.exif_transpose(image)
    image.thumbnail((Config.STICKER_MAX_DIMENSION, Config.STICKER_MAX_DIMENSION), Image.LANCZOS)

    fmt = "PNG" if ext == ".png" else "JPEG"
    image = image.convert("RGBA" if fmt == "PNG" else "RGB")

    def encode(img, quality=85):
        buf = io.BytesIO()
        if fmt == "PNG":
            img.save(buf, format="PNG", optimize=True)
        else:
            img.save(buf, format="JPEG", quality=quality, optimize=True)
        return buf.getvalue()

    quality = 85
    result = encode(image, quality)
    # Если всё ещё больше целевого размера — уменьшаем качество (JPEG) или размер (PNG)
    while len(result) > Config.STICKER_MAX_BYTES and min(image.size) > 64:
        if fmt == "JPEG" and quality > 45:
            quality -= 10
        else:
            w, h = image.size
            image = image.resize((max(1, int(w * 0.8)), max(1, int(h * 0.8))), Image.LANCZOS)
        result = encode(image, quality)
    return result


def save_bytes(data: bytes, kind: str, owner_id: uuid.UUID) -> str:
    """Сохраняет файл и возвращает путь относительно static/."""
    if kind not in ALLOWED_KINDS:
        raise ServiceError(f"Неизвестный тип файла: {kind}", 400, "kind")
    ext = validate_upload(data)
    if kind == "sticker":
        data = process_sticker(data, ext)
    rel_dir = f"{Config.UPLOAD_SUBDIR}/{kind}s/{owner_id.hex}"
    abs_dir = os.path.join(Config.STATIC_FOLDER, *rel_dir.split("/"))
    os.makedirs(abs_dir, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{ext}"
    with open(os.path.join(abs_dir, filename), "wb") as fh:
        fh.write(data)
    return f"{rel_dir}/{filename}"


def save_upload(file_storage, kind: str, owner_id: uuid.UUID) -> str:
    """Сохраняет werkzeug FileStorage (из request.files)."""
    data = file_storage.read(Config.MAX_UPLOAD_BYTES + 1)
    return save_bytes(data, kind, owner_id)


def save_system_image(data: bytes) -> str:
    """Сохраняет системную картинку-шаблон (без владельца).

    Дедуп по SHA-256: одинаковые байты дают один и тот же файл.
    Возвращает путь относительно static/.
    """
    ext = detect_extension(data[:8])
    if ext is None:
        # GIF/WebP и прочее — конвертируем первый кадр в PNG для шаблона
        if len(data) > Config.MAX_UPLOAD_BYTES:
            raise ServiceError("Файл больше 20 МБ", 413, "file")
        if not data:
            raise ServiceError("Файл пустой", 400, "file")
        try:
            image = Image.open(io.BytesIO(data))
            image.load()
            image = image.convert("RGBA")
            buf = io.BytesIO()
            image.save(buf, format="PNG")
            data = buf.getvalue()
        except Exception:
            raise ServiceError("Допустимы только изображения PNG и JPEG", 415, "file")
        ext = ".png"
    else:
        ext = validate_upload(data)

    digest = hashlib.sha256(data).hexdigest()
    rel_dir = f"{Config.UPLOAD_SUBDIR}/templates/_system"
    abs_dir = os.path.join(Config.STATIC_FOLDER, *rel_dir.split("/"))
    os.makedirs(abs_dir, exist_ok=True)
    filename = f"{digest}{ext}"
    full = os.path.join(abs_dir, filename)
    if not os.path.isfile(full):
        with open(full, "wb") as fh:
            fh.write(data)
    return f"{rel_dir}/{filename}"


def resolve_upload_path(rel_path: str) -> str:
    """Абсолютный путь к загруженному файлу с защитой от выхода за пределы uploads/."""
    if not rel_path:
        raise ServiceError("Файл не найден", 404)
    root = os.path.realpath(Config.UPLOAD_FOLDER)
    full = os.path.realpath(os.path.join(Config.STATIC_FOLDER, *rel_path.split("/")))
    if os.path.commonpath([root, full]) != root:
        raise ServiceError("Файл не найден", 404)
    return full


def owner_hex_from_path(rel_path: str) -> str | None:
    """uploads/<kind>s/<owner_hex>/<file> -> owner_hex."""
    parts = rel_path.split("/")
    if len(parts) == 4 and parts[0] == Config.UPLOAD_SUBDIR:
        return parts[2]
    return None


def is_upload(rel_path: str | None) -> bool:
    return bool(rel_path) and rel_path.startswith(Config.UPLOAD_SUBDIR + "/")


def delete_file(rel_path: str | None) -> None:
    """Удаляет только файлы из uploads/ (картинки из static/images не трогаем)."""
    if not is_upload(rel_path):
        return
    try:
        full = resolve_upload_path(rel_path)
    except ServiceError:
        return
    if os.path.isfile(full):
        os.remove(full)
