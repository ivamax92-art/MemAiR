#!/bin/sh
set -e
# Применяем миграции и начальные данные при каждом старте (оба шага идемпотентны)
alembic upgrade head
if [ "${SEED_DEMO:-0}" = "1" ]; then
  python seed.py --demo
else
  python seed.py
fi
exec "$@"
