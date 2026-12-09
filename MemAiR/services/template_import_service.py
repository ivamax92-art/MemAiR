"""Импорт шаблонов-картинок из memegen.link в общую библиотеку.

Картинки-основы берём из официального open-source репозитория memegen (GitHub),
т.к. эндпоинт генерации api.memegen.link/images на некоторых сетях отвечает
слишком медленно. Как запасной вариант используется API memegen.
"""
import time

import requests
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from models import Template
from services import ServiceError
from utils import images

MEMEGEN_TEMPLATES_URL = "https://api.memegen.link/templates/"
MEMEGEN_WIDTH = 800
REQUEST_TIMEOUT = 20
PAUSE_SECONDS = 0.05
USER_AGENT = "MemAiR/1.0 (+https://github.com/ivamax92-art/MemAiR)"

GITHUB_TREE_URL = (
    "https://api.github.com/repos/jacebrowning/memegen/git/trees/main?recursive=1"
)
GITHUB_RAW_BASE = "https://raw.githubusercontent.com/jacebrowning/memegen/main/"
_GITHUB_EXTENSIONS = (".jpg", ".png", ".jpeg", ".gif", ".webp")


def fetch_memegen(timeout: int = REQUEST_TIMEOUT) -> list[dict]:
    """Получить список шаблонов memegen.link (метаданные: id, name, lines, ...)."""
    resp = requests.get(
        MEMEGEN_TEMPLATES_URL, timeout=timeout, headers={"User-Agent": USER_AGENT}
    )
    resp.raise_for_status()
    data = resp.json()
    if not isinstance(data, list):
        raise ServiceError("Некорректный ответ memegen.link", 502)
    return data


def _github_image_map(timeout: int = REQUEST_TIMEOUT) -> dict[str, str]:
    """Карта template_id -> URL картинки default.* в репозитории memegen."""
    try:
        resp = requests.get(
            GITHUB_TREE_URL, timeout=timeout, headers={"User-Agent": USER_AGENT}
        )
        resp.raise_for_status()
        tree = resp.json().get("tree", [])
    except Exception:
        return {}
    mapping = {}
    for node in tree:
        path = node.get("path", "")
        parts = path.split("/")
        if len(parts) == 3 and parts[0] == "templates" and parts[2].startswith("default."):
            mapping[parts[1]] = GITHUB_RAW_BASE + path
    return mapping


def _get(url: str, timeout: int = REQUEST_TIMEOUT) -> requests.Response:
    return requests.get(url, timeout=timeout, headers={"User-Agent": USER_AGENT})


def _download(item: dict, github_map: dict[str, str]) -> bytes:
    """Скачать картинку-основу: GitHub raw -> перебор расширений -> API memegen."""
    template_id = item.get("id")

    url = github_map.get(template_id)
    if url:
        resp = _get(url)
        if resp.status_code == 200 and resp.content:
            return resp.content

    if template_id:
        for ext in _GITHUB_EXTENSIONS:
            resp = _get(f"{GITHUB_RAW_BASE}templates/{template_id}/default{ext}")
            if resp.status_code == 200 and resp.content:
                return resp.content

    blank = item.get("blank")
    if blank:
        sep = "&" if "?" in blank else "?"
        resp = _get(f"{blank}{sep}width={MEMEGEN_WIDTH}")
        resp.raise_for_status()
        return resp.content

    raise ServiceError("Нет изображения для шаблона", 502)


def import_memegen(db: DbSession, limit: int | None = None,
                   only_lines: set[int] | None = None) -> dict:
    """Скачать шаблоны memegen.link и сохранить как общие Template.

    Идемпотентно: уже импортированные (по source_url) пропускаются.
    Ошибка одного шаблона не прерывает импорт.
    """
    templates = fetch_memegen()
    github_map = _github_image_map()
    existing = set(
        db.scalars(select(Template.source_url).where(Template.source_url.is_not(None)))
    )
    added = skipped = errors = 0

    for item in templates:
        if limit is not None and added >= limit:
            break
        source_url = item.get("_self") or f"https://api.memegen.link/templates/{item.get('id')}"
        if source_url in existing:
            skipped += 1
            continue
        if only_lines is not None and item.get("lines") not in only_lines:
            skipped += 1
            continue
        try:
            data = _download(item, github_map)
            path = images.save_system_image(data)
            name = (item.get("name") or item.get("id") or "Шаблон")[:50]
            db.add(Template(owner_id=None, name=name, image_path=path, source_url=source_url))
            db.commit()
            existing.add(source_url)
            added += 1
        except Exception:
            db.rollback()
            errors += 1
        time.sleep(PAUSE_SECONDS)

    return {"added": added, "skipped": skipped, "errors": errors, "total": len(templates)}
