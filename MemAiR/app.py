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
import requests

import database
from blueprints import register_blueprints, validation_errors
from config import Config
from database import SessionLocal
from schemas import PasswordResetConfirmIn, RegisterIn, UserUpdateIn
from services import (
    ServiceError,
    achievement_service,
    content_service,
    social_service,
    sticker_service,
    user_service,
)
from utils.decorators import load_current_user, login_required

app = Flask(__name__)
app.config.from_object(Config)
app.secret_key = Config.SECRET_KEY

# --- НАСТРОЙКИ GIGACHAT ---
GIGACHAT_CREDENTIALS = "MDFhMTdhYTEtMmNlYy03YzAyLWFlYzYtNGU0NDEyZTg4YmUzOjVkYjNlMjUzLTQ4NTktNDg5OS1iMzQ2LTQyMWZhYzBlNzE5Yg=="

# --- ЖЕСТКАЯ ПРИВЯЗКА ПУТЕЙ ---
# Получаем абсолютный путь к папке, где лежит app.py
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Строим путь к папке uploads относительно BASE_DIR
app.config['UPLOAD_FOLDER'] = os.path.join(BASE_DIR, 'static', 'uploads')
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

# Указываем Flask, где искать статические файлы (css, js, images)
app.static_folder = os.path.join(BASE_DIR, 'static')

# --- БАЗА ДАННЫХ (PostgreSQL) и JSON API: /users, /content, /files ---
database.init_app(app)
register_blueprints(app)


def _meme_card(meme, likes=0, dislikes=0, my_vote=0):
    """Мем из БД -> словарь в формате, который ожидают шаблоны feed.html / projects.html."""
    return {
        "id": meme.id,
        "title": meme.title or "Без названия",
        "author": meme.author.display_name if meme.author else "",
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


@app.route("/")
def feed():
    sort_type = request.args.get('sort', 'fresh')
    user = load_current_user()
    db = SessionLocal()
    try:
        rows = content_service.feed_rows(db, sort=sort_type)
        votes = social_service.my_votes(db, user, [m.id for m, _, _ in rows])
        items = [_meme_card(m, likes, dislikes, votes.get(m.id, 0)) for m, likes, dislikes in rows]
    finally:
        db.close()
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

    return render_template("register.html", errors=errors, form=form, user=None)

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        try:
            token = user_service.login(
                SessionLocal(), request.form.get("email", ""), request.form.get("password", "")
            )
        except ServiceError as e:
            flash(e.message)
        else:
            session["token"] = token.access_token
            return redirect(_safe_next("feed"))
    return render_template("login.html", user=None)

@app.route("/logout")
def logout():
    token = session.get("token")
    if token:
        user_service.logout(SessionLocal(), token)
    session.clear()
    return redirect(url_for("feed"))

@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    sent = False
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        if email:
            user_service.request_password_reset(SessionLocal(), email)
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
            user_service.reset_password(SessionLocal(), data.token, data.password)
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
            user_service.update_profile(db, user, UserUpdateIn(display_name=request.form.get("name", "")))
            file = request.files.get("avatar_file")
            if file and file.filename != '':
                user_service.set_avatar_file(db, user, file)
        except ValidationError:
            flash("Имя должно быть от 1 до 20 символов")
        except ServiceError as e:
            flash(e.message)
        else:
            flash("Профиль успешно обновлен!")
        return redirect(url_for("profile"))

    achievement_service.award_if_needed(db, user)
    badges, meme_count = achievement_service.profile_badges(db, user)
    view_user = {"name": user.display_name, "avatar": user.avatar}
    my_projects = content_service.list_my_memes(db, user)
    return render_template(
        "profile.html", user=view_user, email=user.email,
        my_projects=my_projects, badges=badges, meme_count=meme_count,
    )

@app.route("/projects")
@login_required
def projects():
    user = load_current_user()
    my_items = [_meme_card(m) for m in content_service.list_my_memes(SessionLocal(), user)]
    return render_template("projects.html", items=my_items, user=user)

@app.route("/projects/<uuid:project_id>/publish", methods=["POST"])
@login_required
def publish_project(project_id):
    db = SessionLocal()
    try:
        content_service.submit_for_moderation(db, content_service.get_meme(db, project_id), load_current_user())
    except ServiceError as e:
        flash(e.message)
    else:
        flash("Мем отправлен на модерацию")
    return redirect(url_for("projects"))

@app.route("/projects/<uuid:project_id>/delete", methods=["POST"])
@login_required
def delete_project(project_id):
    db = SessionLocal()
    try:
        content_service.delete_meme(db, content_service.get_meme(db, project_id), load_current_user())
    except ServiceError as e:
        flash(e.message)
    return redirect(url_for("projects"))

# ==========================================
# ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ДЛЯ AI
# ==========================================

def generate_image_gigachat(prompt_text):
    """Генерация картинки через встроенную функцию text2image в GigaChat"""
    try:
        giga = GigaChat(
            base_url="https://api.giga.chat/v1",
            credentials=GIGACHAT_CREDENTIALS,
            verify_ssl_certs=False,
            model="GigaChat-2" # Используем стабильную модель для рисования
        )
        
        payload = Chat(
            messages=[
                Messages(role=MessagesRole.SYSTEM, content="Ты — Василий Кандинский. Ты генерируешь изображения по запросу пользователя."),
                Messages(role=MessagesRole.USER, content=prompt_text)
            ],
            function_call="auto"
        )
        
        response = giga.chat(payload)
        answer_text = response.choices[0].message.content
        
        match = re.search(r'<img src="([^"]+)"', answer_text)
        
        if match:
            file_id = match.group(1)
            image = giga.get_image(file_id)
            
            if isinstance(image.content, bytes):
                return base64.b64encode(image.content).decode('utf-8')
            else:
                return image.content
        
        print(f"ОТВЕТ GIGACHAT БЕЗ КАРТИНКИ: {answer_text}")
        return None
        
    except Exception as e:
        print(f"ОШИБКА ГЕНЕРАЦИИ GIGACHAT: {e}")
        return None

def overlay_text_on_image(image_base64, text):
    """Накладывает текст на картинку и возвращает путь к файлу"""
    image_data = base64.b64decode(image_base64)
    img = Image.open(io.BytesIO(image_data)).convert("RGB")
    
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Impact.ttf", size=60)
    except:
        font = ImageFont.load_default()
    
    draw = ImageDraw.Draw(img)
    text = text.upper()
    
    bbox = draw.textbbox((0, 0), text, font=font)
    text_width = bbox[2] - bbox[0]
    x = (img.width - text_width) / 2
    y = 20 
    
    stroke_width = 4
    for dx in range(-stroke_width, stroke_width + 1):
        for dy in range(-stroke_width, stroke_width + 1):
            draw.text((x + dx, y + dy), text, font=font, fill="black")
            
    draw.text((x, y), text, font=font, fill="white")
    
    filename = f"ai_meme_{int(time.time())}.jpg"
    filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
    img.save(filepath)
    
    return url_for('static', filename=f'uploads/{filename}')


# ==========================================
# МАРШРУТ AI-ЧАТА
# ==========================================

@app.route("/api/ai/chat", methods=["POST"])
def ai_chat():
    data = request.get_json()
    user_text = data.get("text", "").strip()
    image_base64 = data.get("image")

    if not user_text and not image_base64:
        return jsonify({"error": "Пустой запрос"}), 400

    lower_text = user_text.lower()

    try:
        giga = GigaChat(
            base_url="https://api.giga.chat/v1",
            credentials=GIGACHAT_CREDENTIALS,
            verify_ssl_certs=False,
            model="GigaChat-2"
        )

        # 1. СЦЕНАРИЙ: Работа с прикрепленной картинкой
        if image_base64:
            image_bytes = base64.b64decode(image_base64)
            uploaded_file = giga.upload_file(("uploaded_image.jpg", image_bytes))
            
            system_prompt = "Ты — помощник по мемам. Опиши картинку и, если пользователь просит, придумай к ней смешную подпись."
            user_prompt = user_text if user_text else "Что на этой картинке? Придумай к ней смешную подпись."
            
            payload = Chat(
                messages=[
                    Messages(role=MessagesRole.SYSTEM, content=system_prompt),
                    Messages(role=MessagesRole.USER, content=user_prompt, 
                             attachments=[{"id": uploaded_file.id_}])
                ]
            )
            response = giga.chat(payload)
            answer = response.choices[0].message.content.strip()
            
            return jsonify({"answer": answer})

        # 2. СЦЕНАРИЙ: Создание полноценного мема
        elif "создай мем" in lower_text or "сделай мем" in lower_text:
            response = giga.chat({
                "messages": [
                    {"role": "system", "content": "Ты — генератор коротких мемных подписей. Отвечай ТОЛЬКО текстом подписи."},
                    {"role": "user", "content": lower_text}
                ]
            })
            caption = response.choices[0].message.content.strip()
            
            prompt_for_bg = lower_text.replace("создай мем", "").replace("сделай мем", "").strip()
            image_b64 = generate_image_gigachat(prompt_for_bg)
            
            if image_b64:
                meme_url = overlay_text_on_image(image_b64, caption)
                return jsonify({"meme_url": meme_url, "caption": caption})
            else:
                return jsonify({"answer": f"Придумал текст: {caption}, но не смог нарисовать фон."})

        # 3. СЦЕНАРИЙ: Просто генерация картинки
        elif any(word in lower_text for word in ["нарисуй", "сгенерируй картинку", "создай картинку", "картинку с", "сгенерируй мем"]):
            prompt = lower_text
            for word in ["нарисуй", "сгенерируй картинку", "создай картинку", "картинку с", "сгенерируй мем"]:
                prompt = prompt.replace(word, "")
            prompt = prompt.strip()
            if not prompt: prompt = "забавный мем"
            
            image_b64 = generate_image_gigachat(prompt)
            if image_b64:
                return jsonify({"image": image_b64})
            return jsonify({"answer": "Не удалось сгенерировать картинку."})

        # 4. СЦЕНАРИЙ: Обычный текстовый чат
        else:
            response = giga.chat({
                "messages": [
                    {"role": "system", "content": "Ты — креативный помощник по мемам. Отвечай кратко, с юмором."},
                    {"role": "user", "content": user_text}
                ]
            })
            answer = response.choices[0].message.content
            return jsonify({"answer": answer})

    except Exception as e:
        print(f"ОШИБКА GIGACHAT: {e}")
        return jsonify({"error": f"Ошибка GigaChat: {str(e)}"}), 500

# ==========================================
# МАРШРУТ РЕДАКТОРА
# ==========================================

@app.route("/api/stickers", methods=["GET"])
def api_stickers():
    """Базовые стикеры (видны всем) и личные стикеры текущего пользователя."""
    stickers_dir = os.path.join(app.static_folder, "stickers")
    global_urls = []
    if os.path.exists(stickers_dir):
        files = [
            f for f in os.listdir(stickers_dir)
            if f.lower().endswith(('.png', '.jpg', '.jpeg', '.gif', '.webp'))
        ]
        files.sort()
        global_urls = [url_for('static', filename=f'stickers/{f}') for f in files]

    db = SessionLocal()
    try:
        mine = sticker_service.list_mine(db, load_current_user())
    finally:
        db.close()
    return jsonify({"global": global_urls, "mine": mine})


@app.route("/api/stickers", methods=["POST"])
@login_required
def upload_sticker():
    """Загрузить личный стикер: картинка уменьшается и сжимается автоматически."""
    file = request.files.get("file")
    if file is None:
        raise ServiceError("Не передан файл (поле file)", 400, "file")
    db = SessionLocal()
    try:
        sticker = sticker_service.create_sticker(db, load_current_user(), file)
    finally:
        db.close()
    return jsonify(sticker), 201


@app.route("/api/stickers/<uuid:sticker_id>", methods=["DELETE"])
@login_required
def delete_sticker(sticker_id):
    db = SessionLocal()
    try:
        sticker_service.delete_sticker(db, load_current_user(), sticker_id)
    finally:
        db.close()
    return "", 204

if __name__ == "__main__":
    app.run(debug=True, port=5001)