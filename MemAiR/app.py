from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from PIL import Image, ImageDraw, ImageFont
from gigachat import GigaChat
from gigachat.models import Chat, Messages, MessagesRole
from pydantic import ValidationError
import re
import os
import base64
import time
import io
import textwrap
import traceback
import json
import uuid

import database
from blueprints import register_blueprints, validation_errors
from config import Config
from database import SessionLocal
from schemas import PasswordResetConfirmIn, RegisterIn, UserUpdateIn, MemeIn
from services import (
    ServiceError,
    achievement_service,
    content_service,
    social_service,
    sticker_service,
    user_service,
)
from utils import images
from utils.decorators import load_current_user, login_required

app = Flask(__name__)
app.config.from_object(Config)
app.secret_key = Config.SECRET_KEY

# --- НАСТРОЙКИ ПУТЕЙ ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
os.makedirs(Config.UPLOAD_FOLDER, exist_ok=True)
app.static_folder = Config.STATIC_FOLDER

# --- БАЗА ДАННЫХ и JSON API ---
database.init_app(app)
register_blueprints(app)


def _meme_card(meme, likes=0, dislikes=0, my_vote=0):
    return {
        "id": meme.id,
        "title": meme.title or "Без названия",
        "author": meme.author.display_name if meme.author else "",
        "author_avatar": meme.author.avatar if meme.author else None,  # <-- ДОБАВИЛИ ЭТО
        "status": meme.status,
        "score": meme.ai_score if meme.ai_score is not None else 0,
        "likes": likes,
        "dislikes": dislikes,
        "my_vote": my_vote,
        "image_url": url_for("static", filename=meme.image_path) if meme.image_path else None,
    }


def _safe_next(default_endpoint):
    nxt = request.args.get("next", "")
    if nxt.startswith("/") and not nxt.startswith("//"):
        return nxt
    return url_for(default_endpoint)


# ==========================================
# HTML-РОУТЫ
# ==========================================

@app.route("/")
def feed():
    sort_type = request.args.get("sort", "fresh")
    user = load_current_user()
    db = SessionLocal()
    try:
        rows = content_service.feed_rows(db, sort=sort_type)
        votes = social_service.my_votes(db, user, [m.id for m, _, _ in rows])
        items = [_meme_card(m, likes, dislikes, votes.get(m.id, 0)) for m, likes, dislikes in rows]
    finally:
        SessionLocal.remove()
    return render_template("feed.html", items=items, user=user, current_sort=sort_type)


@app.route("/memes/<uuid:meme_id>/report", methods=["POST"])
@login_required
def report_meme(meme_id):
    db = SessionLocal()
    try:
        content_service.report_meme(
            db,
            content_service.get_meme(db, meme_id),
            load_current_user(),
            request.form.get("reason", "").strip() or None,
        )
    except ServiceError as e:
        flash(e.message)
    else:
        flash("Жалоба отправлена на проверку")
    finally:
        SessionLocal.remove()
    return redirect(_safe_next("feed"))


@app.route("/editor")
def editor():
    return render_template(
        "editor.html", user=load_current_user(), meme_id=request.args.get("meme_id", "")
    )


@app.route("/ai")
def ai():
    return render_template("ai.html", user=load_current_user())


@app.route("/register", methods=["GET", "POST"])
def register():
    errors, form = {}, {}
    if request.method == "POST":
        form = {k: request.form.get(k, "").strip() for k in ("name", "email")}
        if not request.form.get("agree"):
            errors["agree"] = "Нужно принять условия"
        try:
            data = RegisterIn(
                email=form["email"],
                display_name=form["name"],
                password1=request.form.get("password", ""),
                password2=request.form.get("password2", ""),
            )
        except ValidationError as e:
            messages = {
                "display_name": ("name", "Имя — от 1 до 20 символов"),
                "email": ("email", "Некорректный e-mail (не более 64 символов)"),
                "password1": ("password", "Пароль — от 6 до 64 символов"),
            }
            for field in validation_errors(e):
                key, msg = messages.get(field, ("password2", "Пароли не совпадают"))
                errors.setdefault(key, msg)
            data = None

        if data is not None and not errors:
            db = SessionLocal()
            try:
                user = user_service.register(db, data)
            except ServiceError as e:
                errors[e.field or "email"] = e.message
            else:
                token = user_service.login_new_user(db, user)
                session["token"] = token.access_token
                return redirect(url_for("projects"))
            finally:
                SessionLocal.remove()

    return render_template("register.html", errors=errors, form=form, user=None)


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        db = SessionLocal()
        try:
            token = user_service.login(
                db, request.form.get("email", ""), request.form.get("password", "")
            )
        except ServiceError as e:
            flash(e.message)
        else:
            session["token"] = token.access_token
            return redirect(_safe_next("feed"))
        finally:
            SessionLocal.remove()
    return render_template("login.html", user=None)


@app.route("/logout")
def logout():
    token = session.get("token")
    if token:
        db = SessionLocal()
        try:
            user_service.logout(db, token)
        finally:
            SessionLocal.remove()
    session.clear()
    return redirect(url_for("feed"))


@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    sent = False
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        if email:
            db = SessionLocal()
            try:
                user_service.request_password_reset(db, email)
            finally:
                SessionLocal.remove()
        sent = True
    return render_template("forgot_password.html", sent=sent, user=None)


@app.route("/reset-password", methods=["GET", "POST"])
def reset_password():
    token = request.values.get("token", "")
    error = None
    if request.method == "POST":
        pw, pw2 = request.form.get("password", ""), request.form.get("password2", "")
        try:
            if pw != pw2:
                raise ServiceError("Пароли не совпадают")
            data = PasswordResetConfirmIn(token=token, password=pw)
            db = SessionLocal()
            try:
                user_service.reset_password(db, data.token, data.password)
            finally:
                SessionLocal.remove()
        except ValidationError:
            error = "Пароль — от 6 до 64 символов"
        except ServiceError as e:
            error = e.message
        else:
            session.clear()
            flash("Пароль изменён. Войдите с новым паролем.")
            return redirect(url_for("login"))
    return render_template("reset_password.html", token=token, error=error, user=None)


@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    user = load_current_user()
    db = SessionLocal()

    if request.method == "POST":
        try:
            user_service.update_profile(
                db, user, UserUpdateIn(display_name=request.form.get("name", ""))
            )
            file = request.files.get("avatar_file")
            if file and file.filename != "":
                user_service.set_avatar_file(db, user, file)
        except ValidationError:
            flash("Имя должно быть от 1 до 20 символов")
        except ServiceError as e:
            flash(e.message)
        else:
            flash("Профиль успешно обновлен!")
        finally:
            SessionLocal.remove()
        return redirect(url_for("profile"))

    try:
        achievement_service.award_if_needed(db, user)
        badges, meme_count = achievement_service.profile_badges(db, user)
        view_user = {"name": user.display_name, "avatar": user.avatar}
        my_projects = content_service.list_my_memes(db, user)
    finally:
        SessionLocal.remove()
    return render_template(
        "profile.html", user=view_user, email=user.email,
        my_projects=my_projects, badges=badges, meme_count=meme_count,
    )


@app.route("/projects")
@login_required
def projects():
    user = load_current_user()
    db = SessionLocal()
    try:
        my_items = [_meme_card(m) for m in content_service.list_my_memes(db, user)]
    finally:
        SessionLocal.remove()
    return render_template("projects.html", items=my_items, user=user)


@app.route("/projects/<uuid:project_id>/publish", methods=["POST"])
@login_required
def publish_project(project_id):
    db = SessionLocal()
    try:
        content_service.submit_for_moderation(
            db, content_service.get_meme(db, project_id), load_current_user()
        )
    except ServiceError as e:
        flash(e.message)
    else:
        flash("Мем отправлен на модерацию")
    finally:
        SessionLocal.remove()
    return redirect(url_for("projects"))


@app.route("/projects/<uuid:project_id>/delete", methods=["POST"])
@login_required
def delete_project(project_id):
    db = SessionLocal()
    try:
        content_service.delete_meme(
            db, content_service.get_meme(db, project_id), load_current_user()
        )
    except ServiceError as e:
        flash(e.message)
    finally:
        SessionLocal.remove()
    return redirect(url_for("projects"))

@app.route("/projects/<uuid:project_id>/rate", methods=["POST"])
@login_required
def rate_project(project_id):
    user = load_current_user()
    db = SessionLocal()
    try:
        meme = content_service.get_meme(db, project_id)
        if meme.author_id != user.id and not user.is_admin:
            flash("Оценить мем может только автор")
            return redirect(url_for("projects"))
            
        if not meme.image_path:
            flash("У мема нет картинки для оценки")
            return redirect(url_for("projects"))
        
        score = rate_meme_with_gigachat(meme.image_path)
        
        if score is not None:
            meme.ai_score = score
            db.commit()
            flash(f"Мем оценён! Итоговый балл: {score}/100")
        else:
            flash("Не удалось получить оценку от нейросети")
            
    except Exception as e:
        flash(f"Ошибка: {e}")
    finally:
        SessionLocal.remove()
        
    return redirect(url_for("projects"))


# ==========================================
# AI-ХЕЛПЕРЫ
# ==========================================

def _giga_client():
    return GigaChat(
        base_url=Config.GIGACHAT_BASE_URL,
        credentials=Config.GIGACHAT_CREDENTIALS,
        scope=Config.GIGACHAT_SCOPE,
        verify_ssl_certs=False,
        model=Config.GIGACHAT_MODEL,
        timeout=120,
    )


def _image_from_response(giga, answer_text: str):
    match = re.search(r'!\[[^\]]*\]\(([^)]+)\)', answer_text)
    if match:
        file_id = match.group(1)
        try:
            image = giga.get_image(file_id)
            if isinstance(image.content, bytes):
                return base64.b64encode(image.content).decode("utf-8")
            return image.content
        except Exception as e:
            print(f"get_image (markdown) error: {e}")

    match = re.search(r'<img[^>]+src="([^"]+)"', answer_text)
    if match:
        file_id = match.group(1)
        try:
            image = giga.get_image(file_id)
            if isinstance(image.content, bytes):
                return base64.b64encode(image.content).decode("utf-8")
            return image.content
        except Exception as e:
            print(f"get_image (<img>) error: {e}")

    return None


def generate_image_gigachat(prompt_text):
    try:
        giga = _giga_client()
        payload = Chat(
            messages=[
                Messages(role=MessagesRole.SYSTEM, content="Ты — Василий Кандинский. Ты генерируешь изображения по запросу пользователя."),
                Messages(role=MessagesRole.USER, content=f"Нарисуй: {prompt_text}"),
            ],
            function_call="auto",
        )
        response = giga.chat(payload)
        answer_text = response.choices[0].message.content or ""

        # 1. Проверяем attachments (новый формат)
        attachments = getattr(response.choices[0].message, "attachments", None)
        if attachments:
            try:
                file_id = attachments[0] if isinstance(attachments[0], str) else attachments[0].id_
                image = giga.get_image(file_id)
                if isinstance(image.content, bytes):
                    return base64.b64encode(image.content).decode("utf-8")
                return image.content
            except Exception as e:
                print(f"attachments get_image error: {e}")

        # 2. Проверяем markdown или теги img
        found = _image_from_response(giga, answer_text)
        if found:
            return found

        # 3. Если ничего не нашли — выводим ответ в консоль для отладки
        print(f"ОТВЕТ БЕЗ КАРТИНКИ: {answer_text}")
        return None
    except Exception as e:
        print(f"ОШИБКА ГЕНЕРАЦИИ GIGACHAT: {e}")
        return None


def _load_font(size: int):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        os.path.join(Config.STATIC_FOLDER, "fonts", "Impact.ttf"),
    ]
    for path in candidates:
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    return ImageFont.load_default()

def rate_meme_with_gigachat(image_path):
    """Отправляет картинку в GigaChat и просит оценить её по 5 критериям."""
    try:
        # Читаем файл с диска
        full_path = os.path.join(Config.STATIC_FOLDER, image_path)
        if not os.path.exists(full_path):
            print(f"Файл не найден: {full_path}")
            return None

        with open(full_path, "rb") as f:
            image_bytes = f.read()

        giga = _giga_client()
        uploaded_file = giga.upload_file(("meme_to_rate.jpg", image_bytes))

        system_prompt = (
            "Ты — ОЧЕНЬ строгий критик мемов. Ты видел тысячи мемов и тебя сложно удивить. "
            "Оценивай по шкале от 1 до 100, где:\n"
            "- 1-30: мусор, вообще не смешно, текст не связан с картинкой.\n"
            "- 31-50: слабо, банально, видел такое сто раз.\n"
            "- 51-70: средне, обычный мем, но не вызывает эмоций.\n"
            "- 71-85: хорошо, смешно, можно послать другу.\n"
            "- 86-100: ШЕДЕВР, гениально, такого я ещё не видел.\n"
            "Будь безжалостен. Большинство мемов заслуживают 40-60 баллов. "
            "Ставь высокие баллы только за реально смешные и оригинальные работы. "
            "Твой ответ должен быть ТОЛЬКО валидным JSON-объектом. "
            "Не пиши никакого текста до или после JSON. Не используй markdown-разметку (```json). "
            "Пример: {\"humor\": 45, \"relevance\": 60, \"clarity\": 70, \"creativity\": 35, \"spread\": 50}"
        )
        
        user_prompt = (
            "Оцени этот мем по критериям:\n"
            "1. humor (юмор, смешной ли, есть ли панчлайн)\n"
            "2. relevance (связь текста и картинки)\n"
            "3. clarity (понятность, легко ли считать смысл)\n"
            "4. creativity (оригинальность идеи)\n"
            "5. spread (вирусный потенциал, захочется ли поделиться)\n"
            "Верни ТОЛЬКО JSON с этими пятью полями и числами от 1 до 100."
        )

        payload = Chat(
            messages=[
                Messages(role=MessagesRole.SYSTEM, content=system_prompt),
                Messages(
                    role=MessagesRole.USER, 
                    content=user_prompt, 
                    attachments=[uploaded_file.id_]
                )
            ]
        )
        
        response = giga.chat(payload)
        answer = (response.choices[0].message.content or "").strip()
        
        # Очищаем ответ от markdown
        answer = answer.replace("```json", "").replace("```", "").strip()
        
        print(f"СЫРОЙ ОТВЕТ GIGACHAT: {answer}")

        scores = json.loads(answer)
        
        # Считаем среднее и округляем
        total = sum(scores.values()) / len(scores)
        final_score = round(total)
        
        return final_score

    except Exception as e:
        print(f"ОШИБКА ОЦЕНКИ МЕМА: {e}")
        traceback.print_exc()
        return None


def overlay_text_on_image(image_base64, text, user_id):
    """Накладывает текст и сохраняет в папку пользователя (memes/<user_id>/)."""
    image_data = base64.b64decode(image_base64)
    img = Image.open(io.BytesIO(image_data)).convert("RGB")
    draw = ImageDraw.Draw(img)

    text = (text or "").upper().strip()
    if not text:
        text = "MEME"

    font_size = min(50, img.height // 8)
    wrapped = text
    
    while font_size > 14:
        font = _load_font(font_size)
        avg_char_width = draw.textlength("A", font=font)
        max_chars = int((img.width * 0.8) / max(1, avg_char_width))
        
        wrapped = "\n".join(textwrap.wrap(text, width=max_chars))
        bbox = draw.multiline_textbbox((0, 0), wrapped, font=font, spacing=6)
        
        if (bbox[2] - bbox[0]) <= img.width * 0.8 and (bbox[3] - bbox[1]) <= img.height * 0.4:
            break
        font_size -= 4

    bbox = draw.multiline_textbbox((0, 0), wrapped, font=font, spacing=6)
    text_width = bbox[2] - bbox[0]
    text_height = bbox[3] - bbox[1]
    
    x = max(10, (img.width - text_width) / 2)
    y = img.height - text_height - max(10, int(img.height * 0.05))

    stroke_width = max(2, font_size // 15)
    draw.multiline_text(
        (x, y), wrapped, font=font, fill="white",
        stroke_width=stroke_width, stroke_fill="black",
        spacing=6, align="center",
    )

    # СОХРАНЯЕМ В ПАПКУ ПОЛЬЗОВАТЕЛЯ (memes/<user_id>/)
    rel_dir = f"{Config.UPLOAD_SUBDIR}/memes/{user_id.hex}"
    abs_dir = os.path.join(Config.STATIC_FOLDER, *rel_dir.split("/"))
    os.makedirs(abs_dir, exist_ok=True)
    
    filename = f"ai_meme_{int(time.time())}_{uuid.uuid4().hex[:6]}.jpg"
    filepath = os.path.join(abs_dir, filename)
    img.save(filepath, "JPEG", quality=90)

    return f"{rel_dir}/{filename}"


@app.route("/api/ai/chat", methods=["POST"])
@login_required
def ai_chat():
    data = request.get_json(silent=True) or {}
    user_text = (data.get("text") or "").strip()
    image_base64 = data.get("image")

    if not user_text and not image_base64:
        return jsonify({"error": "Пустой запрос"}), 400

    lower_text = user_text.lower()
    user = load_current_user()
    
    if "chat_history" not in session:
        session["chat_history"] = []
    history = session["chat_history"]

    try:
        giga = _giga_client()

        # ==========================================
        # СЦЕНАРИЙ 3: Прикреплена картинка (Vision + наложение)
        # ==========================================
        if image_base64:
            try:
                image_bytes = base64.b64decode(image_base64)
            except Exception:
                return jsonify({"error": "Некорректная картинка"}), 400

            uploaded_file = giga.upload_file(("uploaded_image.jpg", image_bytes))
            history.append({"role": "user", "content": user_text, "file_id": uploaded_file.id_})

            # Строгий промпт для подписи
            caption_prompt = (
                "Придумай короткую смешную подпись к этой картинке для мема. "
                "Ответь ТОЛЬКО текстом подписи (до 10 слов). Без кавычек, без описания картинки, без слова 'Подпись:'."
            )
            if user_text:
                caption_prompt = f"{user_text}. {caption_prompt}"
            
            payload = Chat(
                messages=[
                    Messages(role=MessagesRole.SYSTEM, content="Ты — генератор коротких мемных подписей. Отвечай ТОЛЬКО текстом подписи."),
                    Messages(role=MessagesRole.USER, content=caption_prompt, attachments=[uploaded_file.id_])
                ]
            )
            response = giga.chat(payload)
            caption = (response.choices[0].message.content or "").strip()
            
            # Очистка от лишних символов
            caption = caption.replace('"', '').replace('«', '').replace('»', '')
            if caption.lower().startswith("подпись:"):
                caption = caption[8:].strip()

            wants_overlay = any(
                w in lower_text
                for w in ("сделай мем", "наложи текст", "мем из", "создай мем", "наложи подпись", "наложи")
            )

            if wants_overlay and caption:
                rel_path = overlay_text_on_image(
                    base64.b64encode(image_bytes).decode("utf-8"), caption, user.id
                )
                
                meme_id = None
                db = SessionLocal()
                try:
                    img_full_path = os.path.join(Config.STATIC_FOLDER, rel_path)
                    from PIL import Image as PILImage
                    with PILImage.open(img_full_path) as im:
                        w, h = im.size
                    meme_data = MemeIn(title=caption[:50] or "Мем из чата", image_path=rel_path, canvas_width=w, canvas_height=h)
                    meme = content_service.create_meme(db, user, meme_data)
                    meme_id = str(meme.id)
                except Exception as e:
                    print(f"ОШИБКА СОЗДАНИЯ ПРОЕКТА: {e}")
                    traceback.print_exc()
                    meme_id = f"ОШИБКА: {e}"
                finally:
                    SessionLocal.remove()

                meme_url = url_for("static", filename=rel_path)
                history.append({"role": "assistant", "content": f"Сделал мем с текстом: {caption}"})
                session["chat_history"] = history
                return jsonify({"meme_url": meme_url, "caption": caption, "meme_id": meme_id})

            # Если просят просто описать/придумать подпись
            history.append({"role": "assistant", "content": caption})
            session["chat_history"] = history
            return jsonify({"answer": caption})

        # ==========================================
        # СЦЕНАРИЙ 4: "Создай мем про..." (Генерация с нуля)
        # ==========================================
        if "создай мем" in lower_text or "сгенерируй мем" in lower_text:
            prompt_for_bg = user_text.replace("создай мем", "").replace("сгенерируй мем", "").strip() or "забавный мем"
            
            # Генерируем фон
            image_b64 = generate_image_gigachat(prompt_for_bg)
            if not image_b64:
                return jsonify({"answer": "Не удалось нарисовать фон. Попробуйте ещё раз или измените запрос."})

            # Придумываем подпись
            response = giga.chat({
                "messages": [
                    {"role": "system", "content": "Ты — генератор коротких мемных подписей. Отвечай ТОЛЬКО текстом подписи (до 10 слов). Без кавычек."},
                    {"role": "user", "content": f"Придумай смешную подпись к картинке на тему: {prompt_for_bg}"}
                ]
            })
            caption = (response.choices[0].message.content or "").strip()
            caption = caption.replace('"', '').replace('«', '').replace('»', '')

            # Накладываем и сохраняем
            rel_path = overlay_text_on_image(image_b64, caption, user.id)
            
            meme_id = None
            db = SessionLocal()
            try:
                img_full_path = os.path.join(Config.STATIC_FOLDER, rel_path)
                from PIL import Image as PILImage
                with PILImage.open(img_full_path) as im:
                    w, h = im.size
                meme_data = MemeIn(title=caption[:50] or "Мем из чата", image_path=rel_path, canvas_width=w, canvas_height=h)
                meme = content_service.create_meme(db, user, meme_data)
                meme_id = str(meme.id)
            except Exception as e:
                print(f"ОШИБКА СОЗДАНИЯ ПРОЕКТА: {e}")
                traceback.print_exc()
                meme_id = f"ОШИБКА: {e}"
            finally:
                SessionLocal.remove()

            meme_url = url_for("static", filename=rel_path)
            history.append({"role": "user", "content": user_text})
            history.append({"role": "assistant", "content": f"Сгенерировал мем: {caption}"})
            session["chat_history"] = history
            return jsonify({"meme_url": meme_url, "caption": caption, "meme_id": meme_id})

        # ==========================================
        # СЦЕНАРИЙ 2: "Нарисуй..." (Просто картинка без текста)
        # ==========================================
        image_triggers = ["нарисуй", "сгенерируй картинку", "создай картинку", "картинку с"]
        if any(word in lower_text for word in image_triggers):
            prompt = user_text
            for word in image_triggers:
                prompt = prompt.replace(word, "")
            prompt = prompt.strip() or "забавная картинка"
            
            image_b64 = generate_image_gigachat(prompt)
            if image_b64:
                return jsonify({"image": image_b64})
            return jsonify({"answer": "Не удалось сгенерировать картинку."})

        # ==========================================
        # СЦЕНАРИЙ 1: Обычный текстовый чат
        # ==========================================
        messages = [{"role": "system", "content": "Ты — креативный помощник по мемам. Отвечай кратко, с юмором."}]
        for msg in history[-10:]:
            messages.append({"role": msg["role"], "content": msg["content"]})
        
        messages.append({"role": "user", "content": user_text})
        
        response = giga.chat({"messages": messages})
        answer = response.choices[0].message.content or ""
        
        history.append({"role": "user", "content": user_text})
        history.append({"role": "assistant", "content": answer})
        session["chat_history"] = history
        
        return jsonify({"answer": answer})

    except Exception as e:
        print(f"ОШИБКА GIGACHAT: {e}")
        traceback.print_exc()
        return jsonify({"error": f"Ошибка GigaChat: {str(e)}"}), 500

# ==========================================
# СТИКЕРЫ
# ==========================================

@app.route("/api/stickers", methods=["GET"])
def api_stickers():
    stickers_dir = os.path.join(app.static_folder, "stickers")
    global_urls = []
    if os.path.exists(stickers_dir):
        files = [
            f
            for f in os.listdir(stickers_dir)
            if f.lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".webp"))
        ]
        files.sort()
        global_urls = [url_for("static", filename=f"stickers/{f}") for f in files]

    db = SessionLocal()
    try:
        mine = sticker_service.list_mine(db, load_current_user())
    finally:
        SessionLocal.remove()
    return jsonify({"global": global_urls, "mine": mine})


@app.route("/api/stickers", methods=["POST"])
@login_required
def upload_sticker():
    file = request.files.get("file")
    if file is None:
        raise ServiceError("Не передан файл (поле file)", 400, "file")
    db = SessionLocal()
    try:
        sticker = sticker_service.create_sticker(db, load_current_user(), file)
    finally:
        SessionLocal.remove()
    return jsonify(sticker), 201


@app.route("/api/stickers/<uuid:sticker_id>", methods=["DELETE"])
@login_required
def delete_sticker(sticker_id):
    db = SessionLocal()
    try:
        sticker_service.delete_sticker(db, load_current_user(), sticker_id)
    finally:
        SessionLocal.remove()
    return "", 204


if __name__ == "__main__":
    app.run(debug=True, port=5001)