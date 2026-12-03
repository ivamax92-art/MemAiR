# MemAiR — запуск с базой данных PostgreSQL

## Быстрый старт (всё в Docker)

```bash
cd MemAiR
cp .env.example .env        # поменяйте SECRET_KEY, JWT_SECRET, ADMIN_PASSWORD
docker compose up -d --build
```

Приложение откроется на http://localhost:8000. Порт меняется переменной `APP_PORT` в `.env`.
При старте контейнер сам применяет миграции (`alembic upgrade head`) и запускает `seed.py`.
Если в `.env` указано `SEED_DEMO=1`, в ленту добавляются демо-мемы.

Данные хранятся в двух томах Docker:
- `pgdata` — база PostgreSQL;
- `uploads` — загруженные картинки (`static/uploads`).

Обычные `docker compose down` и `up` данные не удаляют. Их стирает только `docker compose down -v`.

### Что вписать в `.env`

`SECRET_KEY` и `JWT_SECRET` — длинные случайные строки, каждый генерирует свои:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Запустите команду два раза: первое значение — в `SECRET_KEY`, второе — в `JWT_SECRET`.
`ADMIN_PASSWORD` — пароль администратора, которого создаёт `seed.py`, придумайте любой.

- Значения пишутся в `.env`, а не в `.env.example`. `.env` в git не попадает.
- Никому не отправляйте и не коммитьте свои ключи: у каждого локально свои, это нормально.
- Если поменять `SECRET_KEY` или `JWT_SECRET`, все пользователи разлогинятся.

## Локальная разработка (Flask debug + БД в Docker)

```bash
cd MemAiR
cp .env.example .env
docker compose up -d db                 # только PostgreSQL
python -m venv .venv
.venv\Scripts\activate                  # Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head                    # создать/обновить таблицы
python seed.py --demo                   # админ, достижения, запрещённые темы, демо-мемы
python app.py                           # http://localhost:5001
```

Если порт 5432 уже занят другим PostgreSQL, укажите в `.env`
`POSTGRES_PORT=5433` и `DATABASE_URL=...@localhost:5433/memair`.

## Тесты

```bash
docker compose up -d db
pytest
```

Тесты сами создают отдельную базу `memair_test` и не трогают рабочую.

## Изменение схемы БД

1. Поменяйте модели в `models.py`.
2. Выполните `alembic revision --autogenerate -m "что изменилось"`.
3. Проверьте файл, который появится в `migrations/versions/`.
4. Выполните `alembic upgrade head`.

## Что где лежит

| Файл | Назначение |
|---|---|
| `config.py` | Настройки из переменных окружения (`.env`) |
| `database.py` | engine, `SessionLocal`, `Base` |
| `models.py` | Модели всех таблиц (по ER-схеме из документа проектирования) |
| `schemas.py` | Pydantic-схемы входных и выходных данных |
| `security.py` | Хэши паролей, JWT, хэши токенов |
| `services/user_service.py` | Регистрация, вход/выход, профиль, смена и сброс пароля |
| `services/content_service.py` | Мемы, слои, шаблоны, жалобы |
| `services/admin_service.py` | Статистика, модерация, пользователи, шаблоны, настройки AI |
| `utils/images.py` | Проверка загрузок (PNG/JPEG ≤ 20 МБ) и хранение файлов на диске |
| `utils/decorators.py` | `@login_required`, `@admin_required`, текущий пользователь |
| `blueprints/` | JSON API (`/users`, `/content`, `/files`) и HTML-админка (`/admin`) |
| `templates/admin_*.html` | Страницы админ-панели |
| `migrations/` | Миграции Alembic |
| `seed.py` | Начальные данные |

## Аутентификация

После входа выдаётся JWT, а в таблицу `sessions` записывается sha256 его `jti`.
Поэтому выход, смена или сброс пароля и блокировка сразу делают токен недействительным.

- HTML-страницы хранят токен в cookie-сессии Flask.
- API принимает заголовок `Authorization: Bearer <token>`.

## Админ-панель

Доступна администратору по адресу http://localhost:8000/admin (ссылка «Админ-панель» появляется в меню пользователя).
Разделы:

- **Дашборд** — статистика и последние действия администраторов.
- **Модерация мемов** — очередь на проверку (мемы со статусом «на модерации» и жалобами), одобрение, отклонение, редактирование названия/описания и удаление; журнал модерации.
- **Пользователи** — блокировка/разблокировка (сессии сразу отзываются) и выдача/снятие роли администратора.
- **Шаблоны** — просмотр и удаление шаблонов.
- **Настройки AI** — стоп-слова, максимум регенераций и список запрещённых тем.

Пользователь может пожаловаться на мем кнопкой «Пожаловаться» в ленте. Жалоба переводит опубликованный мем в статус «на модерации» и попадает в очередь админ-панели.

## Сохранение проектов

В редакторе (`/editor`) есть поле названия и кнопка «Сохранить проект». Сохранение:

- загружает фон и готовую картинку мема на сервер (`/files`);
- создаёт или обновляет **тот же** мем и сохраняет все слои (`PUT /content/memes/<id>/layers`);
- проект появляется в «Мои проекты», откуда его можно открыть заново (`/editor?meme_id=<id>`) — фон, текст, стикеры и штрихи восстанавливаются.

Публикация идёт только через модерацию: кнопка «Отправить на модерацию» в «Моих проектах» переводит мем в статус `on_moderation`, а в ленту он попадает после одобрения администратором. Правка уже опубликованного мема и повторное сохранение отправляют его на проверку заново, обновляя ту же публикацию (без дубля).

## JSON API

Все запросы и ответы — в формате JSON. Ошибки возвращаются так:
`{"error": "...", "errors": {"поле": "..."}}`.

| Метод и путь | Описание |
|---|---|
| `POST /users/register` | `{email, display_name, password1, password2}` → `{user, access_token}` |
| `POST /users/login` | `{email, password}` → `{access_token, token_type}` |
| `POST /users/logout` | Завершить текущую сессию |
| `GET /users/me`, `PATCH /users/me` | Свой профиль (`display_name`, `avatar_path`) |
| `POST /users/change-password` | `{old_password, new_password1, new_password2}` |
| `POST /users/password-reset` | `{email}`: отправить письмо со ссылкой |
| `POST /users/password-reset/confirm` | `{token, password}` |
| `POST /files` | multipart: `file` (PNG/JPEG) и `kind` (`avatar`/`template`/`meme`/`export`) → `{path, url}` |
| `GET /files/<path>`, `DELETE /files/<path>` | Скачать или удалить свой файл |
| `GET /content/memes` | Мои проекты |
| `POST /content/memes` | Создать мем (черновик) |
| `GET /content/memes/<id>` | Получить мем: доступен всем по ссылке |
| `PATCH /content/memes/<id>` | Изменить мем: только автор |
| `DELETE /content/memes/<id>` | Удалить мем: только автор |
| `GET /content/memes/<id>/layers` | Слои мема |
| `POST /content/memes/<id>/layers` | Добавить слой |
| `PUT /content/memes/<id>/layers` | Сохранить все слои редактора одним запросом |
| `POST /content/memes/<id>/submit` | Отправить мем на модерацию (автор/админ) |
| `PUT /content/layers/<id>`, `DELETE /content/layers/<id>` | Изменить или удалить один слой |
| `POST /content/memes/<id>/save-as-template` | Сохранить мем как шаблон |
| `GET /content/templates?q=` | Каталог шаблонов с поиском |
| `POST /content/templates` | Создать шаблон |
| `GET /content/templates/<id>` | Получить шаблон |
| `DELETE /content/templates/<id>` | Удалить свой шаблон |

Без настроенной почты (`MAIL_SERVER` в `.env`) ссылка для сброса пароля пишется в лог сервера.
