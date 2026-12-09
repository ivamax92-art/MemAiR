"""Импорт шаблонов-картинок из memegen.link в общую библиотеку.

    python import_templates.py              # все шаблоны
    python import_templates.py --limit 20   # первые 20 новых
    python import_templates.py --lines 2,3  # только с 2 или 3 строками
"""
import argparse

from database import SessionLocal
from services import template_import_service


def main() -> None:
    parser = argparse.ArgumentParser(description="Импорт шаблонов из memegen.link")
    parser.add_argument("--limit", type=int, default=None,
                        help="сколько новых шаблонов добавить (по умолчанию все)")
    parser.add_argument("--lines", type=str, default=None,
                        help="фильтр по числу строк, например 2,3")
    args = parser.parse_args()

    only_lines = None
    if args.lines:
        only_lines = {int(x) for x in args.lines.split(",") if x.strip()}

    db = SessionLocal()
    try:
        summary = template_import_service.import_memegen(
            db, limit=args.limit, only_lines=only_lines
        )
    finally:
        SessionLocal.remove()

    print(
        "Добавлено: {added}, пропущено: {skipped}, ошибок: {errors} "
        "(всего в источнике: {total})".format(**summary)
    )


if __name__ == "__main__":
    main()
