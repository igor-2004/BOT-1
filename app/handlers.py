import io
import time
import threading
import logging
import sqlite3
from datetime import datetime
from telebot import types
from .bot_instance import bot
from .config import CHANNEL_ID, CHANNEL_LINK, USE_OVERLAY_ON_IMAGE, SEND_COOLDOWN_SECONDS
from . import db, images, utils

logger = logging.getLogger("photo_bot.handlers")

# simple in-memory FSM
_states = {}

def set_state(user_id, key, value):
    _states.setdefault(user_id, {})[key] = value

def get_state(user_id, key, default=None):
    return _states.get(user_id, {}).get(key, default)

def clear_state(user_id):
    if user_id in _states:
        del _states[user_id]

# Keyboards

def main_keyboard(user_id: int = None):
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add(types.KeyboardButton("📸 Отправить фото"))
    kb.add(types.KeyboardButton("🔗 Ссылка на канал"))
    if user_id and db.is_admin(user_id):
        kb.add(types.KeyboardButton("🔧 Админ-панель"))
    return kb

def sendphoto_menu():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add(types.KeyboardButton("Одиночное фото"))
    kb.add(types.KeyboardButton("Альбомное фото"))
    kb.add(types.KeyboardButton("Назад"))
    return kb

def yes_no_kb():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
    kb.add("Да", "Нет")
    return kb

# Admin keyboards

def admin_main_kb():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add("ID СМС")
    kb.add("Админ")
    kb.add("Модерка")
    kb.add("Бан")
    kb.add("Назад")
    return kb

def admin_sub_kb():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add("Добавить админа", "Удалить админа")
    kb.add("Список админов")
    kb.add("Назад")
    return kb

def moder_sub_kb():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add("Добавить модера", "Удалить модера")
    kb.add("Список модераторов")
    kb.add("Назад")
    return kb

def ban_sub_kb():
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    kb.add("Забанить пользователя", "Разбанить пользователя")
    kb.add("Список забаненных")
    kb.add("Назад")
    return kb

# Subscription check

def user_is_subscribed(user_id: int) -> bool:
    try:
        cm = bot.get_chat_member(CHANNEL_ID, user_id)
        status = getattr(cm, "status", "")
        return status in ("member", "creator", "administrator", "owner")
    except Exception:
        return False

def check_send_cooldown(user_id: int) -> int | None:
    last = db.get_last_submission_time(user_id)
    if not last:
        return None
    elapsed = int(time.time()) - last
    if elapsed >= SEND_COOLDOWN_SECONDS:
        return None
    return SEND_COOLDOWN_SECONDS - elapsed

# Handlers

@bot.message_handler(commands=["start"])
def cmd_start(message):
    clear_state(message.from_user.id)
    if not utils.is_within_working_hours():
        bot.send_message(message.chat.id, "Бот работает с 07:00 до 22:00 МСК. Попробуйте позже.")
        return
    bot.send_message(message.chat.id, "Добро пожаловать! Выберите действие:", reply_markup=main_keyboard(message.from_user.id))

@bot.message_handler(func=lambda m: m.text == "🔗 Ссылка на канал")
def send_channel_link(message):
    if not utils.is_within_working_hours():
        bot.send_message(message.chat.id, "Бот работает с 07:00 до 22:00 МСК. Попробуйте позже.")
        return
    bot.send_message(message.chat.id, f"Ссылка на канал: {CHANNEL_LINK}", reply_markup=main_keyboard(message.from_user.id))

@bot.message_handler(func=lambda m: m.text == "📸 Отправить фото")
def menu_send_photo(message):
    user_id = message.from_user.id
    if db.is_banned(user_id):
        bot.reply_to(message, "Вы забанены и не можете отправлять фото.")
        return
    if not utils.is_within_working_hours():
        bot.send_message(message.chat.id, "Бот работает с 07:00 до 22:00 МСК. Попробуйте позже.")
        return
    if not user_is_subscribed(user_id):
        kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
        kb.add("🔗 Ссылка на канал")
        bot.send_message(message.chat.id, "Для отправки фото нужно подписаться на канал. Подпишитесь и снова нажмите \"📸 Отправить фото\".", reply_markup=kb)
        return
    remaining = check_send_cooldown(user_id)
    if remaining:
        bot.send_message(message.chat.id, f"Вы можете отправить фото через {utils.seconds_to_human(remaining)}.", reply_markup=main_keyboard(user_id))
        return
    set_state(user_id, "flow", "send_photo")
    bot.send_message(user_id, "Выберите режим отправки:", reply_markup=sendphoto_menu())

@bot.message_handler(func=lambda m: m.text == "Одиночное фото")
def start_single(message):
    user_id = message.from_user.id
    if db.is_banned(user_id):
        bot.reply_to(message, "Вы забанены и не можете отправлять фото.")
        return
    if not utils.is_within_working_hours():
        bot.send_message(message.chat.id, "Бот работает с 07:00 до 22:00 МСК. Попробуйте позже.")
        return
    if not user_is_subscribed(user_id):
        kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
        kb.add("🔗 Ссылка на канал")
        bot.send_message(message.chat.id, "Подпишитесь на канал, чтобы отправлять одиночные фото.", reply_markup=kb)
        return
    remaining = check_send_cooldown(user_id)
    if remaining:
        bot.send_message(message.chat.id, f"Вы можете отправить фото через {utils.seconds_to_human(remaining)}.", reply_markup=main_keyboard(user_id))
        return
    set_state(user_id, "mode", "single")
    bot.send_message(user_id, "Отправьте 1 фото (как файл или фото).", reply_markup=types.ReplyKeyboardMarkup(resize_keyboard=True).add("Отмена"))

@bot.message_handler(func=lambda m: m.text == "Альбомное фото")
def start_album(message):
    user_id = message.from_user.id
    if db.is_banned(user_id):
        bot.reply_to(message, "Вы забанены и не можете отправлять фото.")
        return
    if not utils.is_within_working_hours():
        bot.send_message(message.chat.id, "Бот работает с 07:00 до 22:00 МСК. Попробуйте позже.")
        return
    if not user_is_subscribed(user_id):
        kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
        kb.add("🔗 Ссылка на канал")
        bot.send_message(message.chat.id, "Подпишитесь на канал, чтобы отправлять альбомы.", reply_markup=kb)
        return
    remaining = check_send_cooldown(user_id)
    if remaining:
        bot.send_message(message.chat.id, f"Вы можете отправить альбом через {utils.seconds_to_human(remaining)}.", reply_markup=main_keyboard(user_id))
        return
    set_state(user_id, "mode", "album_wait_media_group")
    bot.send_message(message.chat.id, "Отправьте альбом (несколько фото одним сообщением, 2–10).", reply_markup=types.ReplyKeyboardMarkup(resize_keyboard=True).add("Отмена"))

@bot.message_handler(func=lambda m: m.text == "Назад")
def go_back(message):
    uid = message.from_user.id
    clear_state(uid)
    bot.send_message(message.chat.id, "Главное меню:", reply_markup=main_keyboard(uid))

@bot.message_handler(content_types=["photo", "document"])
def handle_photo(message):
    user_id = message.from_user.id
    if db.is_banned(user_id):
        bot.reply_to(message, "Вы забанены.")
        return
    if not utils.is_within_working_hours():
        bot.send_message(message.chat.id, "Бот работает с 07:00 до 22:00 МСК. Попробуйте позже.")
        return

    mode = get_state(user_id, "mode")
    if mode == "single":
        file_id = None
        mime_type = ""
        if message.photo:
            file_id = message.photo[-1].file_id
            mime_type = "image/jpeg"  # Предполагаем
        elif message.document:
            mime_type = message.document.mime_type or ""
            if mime_type.startswith("image/"):
                file_id = message.document.file_id
        if not file_id:
            bot.reply_to(message, "Пожалуйста, отправьте изображение (JPEG/PNG).")
            return
        set_state(user_id, "single_photo", file_id)
        set_state(user_id, "mode", "single_wait_comment")
        bot.send_message(message.chat.id, "Отправьте комментарий для фото (или напишите '-' для пустого комментария).", reply_markup=types.ReplyKeyboardMarkup(resize_keyboard=True).add("Отмена"))
        return

    if mode == "album_wait_media_group":
        mgid = getattr(message, "media_group_id", None)
        if not mgid:
            bot.reply_to(message, "Альбом нужно отправить как одно сообщение (альбом). Попробуйте снова.")
            return

        album_collection = get_state(user_id, "album_collection") or {}
        entry = album_collection.get(mgid)
        if not entry:
            entry = {"photos": [], "collecting": True}
            album_collection[mgid] = entry
            set_state(user_id, "album_collection", album_collection)

            mime_type = ""
            file_id = None
            if message.photo:
                file_id = message.photo[-1].file_id
                mime_type = "image/jpeg"
            elif message.document:
                mime_type = message.document.mime_type or ""
                if mime_type.startswith("image/"):
                    file_id = message.document.file_id
            if file_id:
                entry["photos"].append(file_id)

            def finalize_album_for_mgid(u_id=user_id, m_id=mgid):
                ac = get_state(u_id, "album_collection") or {}
                e = ac.get(m_id)
                if not e:
                    return
                current_photos = e.get("photos", [])
                ac.pop(m_id, None)
                set_state(u_id, "album_collection", ac)

                if len(current_photos) < 2:
                    bot.send_message(u_id, "Не удалось получить альбом с >=2 фото. Попробуйте ещё раз.", reply_markup=main_keyboard(u_id))
                    clear_state(u_id)
                    return
                set_state(u_id, "album_photos", current_photos)
                set_state(u_id, "mode", "album_wait_comment")
                bot.send_message(u_id, f"Получено {len(current_photos)} фото в альбоме. Отправьте комментарий для альбома (или '-' для пустого).", reply_markup=types.ReplyKeyboardMarkup(resize_keyboard=True).add("Отмена"))

            threading.Timer(1.5, finalize_album_for_mgid).start()
        else:
            mime_type = ""
            file_id = None
            if message.photo:
                file_id = message.photo[-1].file_id
                mime_type = "image/jpeg"
            elif message.document:
                mime_type = message.document.mime_type or ""
                if mime_type.startswith("image/"):
                    file_id = message.document.file_id
            if file_id:
                entry["photos"].append(file_id)
            album_collection[mgid] = entry
            set_state(user_id, "album_collection", album_collection)
        return

    bot.reply_to(message, "Сначала выберите действие: /start")

@bot.message_handler(func=lambda m: get_state(m.from_user.id, "mode") in ["single_wait_comment", "album_wait_comment"])
def handle_comment(message):
    user_id = message.from_user.id
    if not utils.is_within_working_hours():
        bot.send_message(message.chat.id, "Бот работает с 07:00 до 22:00 МСК. Попробуйте позже.")
        return
    if message.text == "Отмена":
        clear_state(user_id)
        bot.send_message(user_id, "Отменено.", reply_markup=main_keyboard(user_id))
        return
    comment = message.text if message.text != "-" else ""
    set_state(user_id, "last_comment", comment)
    set_state(user_id, "mode", "ask_nick")
    bot.send_message(message.chat.id, "Хотите прикрепить ваш ник к публикации?", reply_markup=yes_no_kb())

@bot.message_handler(func=lambda m: get_state(m.from_user.id, "mode") == "ask_nick")
def handle_nick_choice(message):
    user_id = message.from_user.id
    if not utils.is_within_working_hours():
        bot.send_message(message.chat.id, "Бот работает с 07:00 до 22:00 МСК. Попробуйте позже.")
        return
    choice = message.text
    if choice not in ("Да", "Нет"):
        bot.reply_to(message, "Выберите Да или Нет.")
        return
    attach_nick = (choice == "Да")
    comment = get_state(user_id, "last_comment", "")
    username = message.from_user.username if attach_nick else None

    single_file = get_state(user_id, "single_photo")
    album_files = get_state(user_id, "album_photos", [])

    try:
        if single_file:
            internal_id = db.save_submission(user_id, username or "", "single", 0, 0)
            caption = config_build_caption("Фото", internal_id, username, comment or "")
            bf = utils.download_file_bytes(single_file)
            if not bf:
                raise Exception("Не удалось скачать файл.")
            if USE_OVERLAY_ON_IMAGE:
                bf2 = images.overlay_id_on_image(bf, str(internal_id))
                bio = io.BytesIO(bf2)
                bio.name = f"{internal_id}.jpg"
                sent = bot.send_photo(CHANNEL_ID, bio, caption=caption)
            else:
                sent = bot.send_photo(CHANNEL_ID, single_file, caption=caption)

            channel_mid = sent.message_id
            conn = sqlite3.connect(db.DB_PATH)
            c = conn.cursor()
            c.execute("UPDATE submissions SET channel_message_id=? WHERE id=?", (channel_mid, internal_id))
            c.execute("UPDATE admin_view SET channel_message_id=? WHERE internal_id=?", (channel_mid, internal_id))
            conn.commit()
            conn.close()
            bot.send_message(message.chat.id, f"Фото отправлено. Номер: {internal_id}", reply_markup=main_keyboard(user_id))

        elif album_files:
            internal_id = db.save_submission(user_id, username or "", "album", 0, len(album_files))

            media = []
            id_str = str(internal_id)
            for idx, fid in enumerate(album_files):
                bf = utils.download_file_bytes(fid)
                if not bf:
                    raise Exception("Не удалось скачать файл в альбоме.")
                if USE_OVERLAY_ON_IMAGE:
                    bf2 = images.overlay_id_on_image(bf, id_str)
                    bio = io.BytesIO(bf2)
                    bio.name = f"{internal_id}-{idx}.jpg"
                else:
                    bio = io.BytesIO(bf)
                    bio.name = f"{internal_id}-{idx}.jpg"
                if idx == 0:
                    caption_first = config_build_caption("Альбом", internal_id, username, comment or "")
                    media.append(types.InputMediaPhoto(bio.read(), caption=caption_first))
                else:
                    media.append(types.InputMediaPhoto(bio.read()))

            sent_msgs = bot.send_media_group(CHANNEL_ID, media)
            channel_mid = sent_msgs[0].message_id if sent_msgs else 0

            conn = sqlite3.connect(db.DB_PATH)
            c = conn.cursor()
            c.execute("UPDATE submissions SET channel_message_id=? WHERE id=?", (channel_mid, internal_id))
            c.execute("UPDATE admin_view SET channel_message_id=? WHERE internal_id=?", (channel_mid, internal_id))
            conn.commit()
            conn.close()

            bot.send_message(message.chat.id, f"Альбом отправлен. Номер: {internal_id}", reply_markup=main_keyboard(user_id))
        else:
            bot.send_message(message.chat.id, "Нет данных для отправки. Начните заново.", reply_markup=main_keyboard(user_id))

    except Exception as e:
        logger.exception("Ошибка при отправке: %s", e)
        bot.send_message(message.chat.id, f"Ошибка при отправке: {str(e)}. Проверьте, является ли бот админом в канале.", reply_markup=main_keyboard(user_id))

    clear_state(user_id)

# Helper: build caption

def config_build_caption(kind: str, internal_id: int, username: str | None, comment: str) -> str:
    nick_line = f"@{username}" if username else "—"
    line = "=" * 20
    parts = [
        f"{kind}",
        line,
        nick_line,
        line,
        "⬇️ Клиент ⬇️",
        "",
    ]
    if (comment or "").strip():
        parts.append(comment.strip())
        parts.append("")
    parts.append(f"id сообщения - ({internal_id})")
    return "\n".join(parts)

# Admin panel handlers

@bot.message_handler(func=lambda m: m.text == "🔧 Админ-панель")
def open_admin_panel(message):
    uid = message.from_user.id
    if not db.is_admin(uid):
        bot.reply_to(message, "Доступ запрещён.")
        return
    bot.send_message(uid, "Админ-панель:", reply_markup=admin_main_kb())

@bot.message_handler(func=lambda m: m.text == "ID СМС")
def admin_show_id_sms(message):
    uid = message.from_user.id
    if not (db.is_admin(uid) or db.is_moder(uid)):
        bot.reply_to(message, "Доступ запрещён.")
        return
    conn = sqlite3.connect(db.DB_PATH)
    c = conn.cursor()
    c.execute("SELECT internal_id, user_id, username, channel_message_id FROM admin_view ORDER BY created_at DESC LIMIT 200")
    rows = c.fetchall()
    conn.close()
    if not rows:
        bot.send_message(uid, "Список пуст.")
        return
    texts = []
    for r in rows:
        internal_id, user_id, username, ch_mid = r
        username_str = f"@{username}" if username else "None"
        texts.append(f"Internal: {internal_id} | User ID: {user_id} | Channel Msg: {ch_mid} | Username: {username_str}")
    chunk_size = 20
    for i in range(0, len(texts), chunk_size):
        bot.send_message(uid, "\n".join(texts[i : i + chunk_size]))

@bot.message_handler(func=lambda m: m.text == "Админ")
def admin_sub_menu(message):
    uid = message.from_user.id
    if not db.is_admin(uid):
        bot.reply_to(message, "Доступ запрещён.")
        return
    bot.send_message(uid, "Управление админами:", reply_markup=admin_sub_kb())

@bot.message_handler(func=lambda m: m.text == "Добавить админа")
def add_admin_handler(message):
    uid = message.from_user.id
    if not db.is_admin(uid):
        bot.reply_to(message, "Доступ запрещён.")
        return
    set_state(uid, "admin_action", "add_admin")
    bot.send_message(uid, "Введите user_id для добавления в админы:", reply_markup=types.ReplyKeyboardMarkup(resize_keyboard=True).add("Отмена"))

@bot.message_handler(func=lambda m: m.text == "Удалить админа")
def remove_admin_handler(message):
    uid = message.from_user.id
    if not db.is_admin(uid):
        bot.reply_to(message, "Доступ запрещён.")
        return
    set_state(uid, "admin_action", "remove_admin")
    bot.send_message(uid, "Введите user_id для удаления из админов:", reply_markup=types.ReplyKeyboardMarkup(resize_keyboard=True).add("Отмена"))

@bot.message_handler(func=lambda m: get_state(m.from_user.id, "admin_action") in ["add_admin", "remove_admin"])
def process_admin_action(message):
    uid = message.from_user.id
    if message.text == "Отмена":
        clear_state(uid)
        bot.send_message(uid, "Отменено.", reply_markup=admin_main_kb())
        return
    try:
        target_id = int(message.text)
    except ValueError:
        bot.reply_to(message, "Неверный user_id. Введите число.")
        return
    action = get_state(uid, "admin_action")
    if action == "add_admin":
        db.add_admin(target_id)
        bot.send_message(uid, f"User {target_id} добавлен в админы.")
    elif action == "remove_admin":
        db.remove_admin(target_id)
        bot.send_message(uid, f"User {target_id} удалён из админов.")
    clear_state(uid)
    bot.send_message(uid, "Действие выполнено.", reply_markup=admin_main_kb())

@bot.message_handler(func=lambda m: m.text == "Список админов")
def show_admins_list(message):
    uid = message.from_user.id
    if not db.is_admin(uid):
        bot.reply_to(message, "Доступ запрещён.")
        return
    admins = db.get_admins_list()
    if not admins:
        bot.send_message(uid, "Список админов пуст.")
        return
    bot.send_message(uid, "Админы:\n" + "\n".join(str(a) for a in admins))

@bot.message_handler(func=lambda m: m.text == "Модерка")
def moder_sub_menu(message):
    uid = message.from_user.id
    if not db.is_admin(uid):
        bot.reply_to(message, "Доступ запрещён.")
        return
    bot.send_message(uid, "Управление модераторами:", reply_markup=moder_sub_kb())

@bot.message_handler(func=lambda m: m.text == "Добавить модера")
def add_moder_handler(message):
    uid = message.from_user.id
    if not db.is_admin(uid):
        bot.reply_to(message, "Доступ запрещён.")
        return
    set_state(uid, "moder_action", "add_moder")
    bot.send_message(uid, "Введите user_id для добавления в модераторы:", reply_markup=types.ReplyKeyboardMarkup(resize_keyboard=True).add("Отмена"))

@bot.message_handler(func=lambda m: m.text == "Удалить модера")
def remove_moder_handler(message):
    uid = message.from_user.id
    if not db.is_admin(uid):
        bot.reply_to(message, "Доступ запрещён.")
        return
    set_state(uid, "moder_action", "remove_moder")
    bot.send_message(uid, "Введите user_id для удаления из модераторов:", reply_markup=types.ReplyKeyboardMarkup(resize_keyboard=True).add("Отмена"))

@bot.message_handler(func=lambda m: get_state(m.from_user.id, "moder_action") in ["add_moder", "remove_moder"])
def process_moder_action(message):
    uid = message.from_user.id
    if message.text == "Отмена":
        clear_state(uid)
        bot.send_message(uid, "Отменено.", reply_markup=admin_main_kb())
        return
    try:
        target_id = int(message.text)
    except ValueError:
        bot.reply_to(message, "Неверный user_id. Введите число.")
        return
    action = get_state(uid, "moder_action")
    if action == "add_moder":
        db.add_moder(target_id)
        bot.send_message(uid, f"User {target_id} добавлен в модераторы.")
    elif action == "remove_moder":
        db.remove_moder(target_id)
        bot.send_message(uid, f"User {target_id} удалён из модераторов.")
    clear_state(uid)
    bot.send_message(uid, "Действие выполнено.", reply_markup=admin_main_kb())

@bot.message_handler(func=lambda m: m.text == "Список модераторов")
def show_moders_list(message):
    uid = message.from_user.id
    if not db.is_admin(uid):
        bot.reply_to(message, "Доступ запрещён.")
        return
    moders = db.get_moders_list()
    if not moders:
        bot.send_message(uid, "Список модераторов пуст.")
        return
    bot.send_message(uid, "Модераторы:\n" + "\n".join(str(m) for m in moders))

@bot.message_handler(func=lambda m: m.text == "Бан")
def ban_sub_menu(message):
    uid = message.from_user.id
    if not (db.is_admin(uid) or db.is_moder(uid)):
        bot.reply_to(message, "Доступ запрещён.")
        return
    bot.send_message(uid, "Управление банами:", reply_markup=ban_sub_kb())

@bot.message_handler(func=lambda m: m.text == "Забанить пользователя")
def ban_user_handler(message):
    uid = message.from_user.id
    if not (db.is_admin(uid) or db.is_moder(uid)):
        bot.reply_to(message, "Доступ запрещён.")
        return
    set_state(uid, "ban_action", "ban_input")
    bot.send_message(uid, "Введите user_id, @username, номер (id сообщения) или channel_message_id для бана:", reply_markup=types.ReplyKeyboardMarkup(resize_keyboard=True).add("Отмена"))

@bot.message_handler(func=lambda m: get_state(m.from_user.id, "ban_action") == "ban_input")
def ban_get_target(message):
    uid = message.from_user.id
    if message.text == "Отмена":
        clear_state(uid)
        bot.send_message(uid, "Отменено.", reply_markup=admin_main_kb())
        return
    input_val = message.text.strip()
    target_id = None
    error = None
    if input_val.startswith('@'):
        username = input_val[1:]
        target_id = db.get_user_id_by_username(username)
        if not target_id:
            error = f"Пользователь @{username} не найден в submissions."
    else:
        try:
            num = int(input_val)
            if 100000 <= num <= 999999:  # internal_id
                target_id = db.get_user_id_by_internal_id(num)
                if not target_id:
                    error = f"Номер (id сообщения) {num} не найден."
            if target_id is None:
                target_id = db.get_user_id_by_channel_message_id(num)
                if not target_id:
                    target_id = num  # assume user_id
        except ValueError:
            error = "Неверный ввод. Введите user_id, @username, номер (id сообщения) или channel_message_id."
    if error:
        bot.reply_to(message, error)
        return
    set_state(uid, "ban_user_id", target_id)
    set_state(uid, "ban_action", "ban_days")
    bot.send_message(uid, "Введите длительность бана в днях (0 для перманентного):")

@bot.message_handler(func=lambda m: get_state(m.from_user.id, "ban_action") == "ban_days")
def ban_get_reason(message):
    uid = message.from_user.id
    try:
        days = int(message.text)
    except ValueError:
        bot.reply_to(message, "Неверное число дней. Введите число.")
        return
    set_state(uid, "ban_days", days)
    set_state(uid, "ban_action", "ban_reason")
    bot.send_message(uid, "Введите причину бана:")

@bot.message_handler(func=lambda m: get_state(m.from_user.id, "ban_action") == "ban_reason")
def process_ban(message):
    uid = message.from_user.id
    reason = message.text
    target_id = get_state(uid, "ban_user_id")
    days = get_state(uid, "ban_days")
    db.ban_user_by_userid(target_id, days, reason, uid)
    bot.send_message(uid, f"User {target_id} забанен на {days} дней по причине: {reason}.")
    clear_state(uid)
    bot.send_message(uid, "Действие выполнено.", reply_markup=admin_main_kb())

@bot.message_handler(func=lambda m: m.text == "Разбанить пользователя")
def unban_user_handler(message):
    uid = message.from_user.id
    if not (db.is_admin(uid) or db.is_moder(uid)):
        bot.reply_to(message, "Доступ запрещён.")
        return
    set_state(uid, "ban_action", "unban_input")
    bot.send_message(uid, "Введите user_id, @username, номер (id сообщения) или channel_message_id для разбана:", reply_markup=types.ReplyKeyboardMarkup(resize_keyboard=True).add("Отмена"))

@bot.message_handler(func=lambda m: get_state(m.from_user.id, "ban_action") == "unban_input")
def process_unban(message):
    uid = message.from_user.id
    if message.text == "Отмена":
        clear_state(uid)
        bot.send_message(uid, "Отменено.", reply_markup=admin_main_kb())
        return
    input_val = message.text.strip()
    target_id = None
    error = None
    if input_val.startswith('@'):
        username = input_val[1:]
        target_id = db.get_user_id_by_username(username)
        if not target_id:
            error = f"Пользователь @{username} не найден в submissions."
    else:
        try:
            num = int(input_val)
            if 100000 <= num <= 999999:  # internal_id
                target_id = db.get_user_id_by_internal_id(num)
                if not target_id:
                    error = f"Номер (id сообщения) {num} не найден."
            if target_id is None:
                target_id = db.get_user_id_by_channel_message_id(num)
                if not target_id:
                    target_id = num  # assume user_id
        except ValueError:
            error = "Неверный ввод. Введите user_id, @username, номер (id сообщения) или channel_message_id."
    if error:
        bot.reply_to(message, error)
        return
    db.unban_user(target_id)
    bot.send_message(uid, f"User {target_id} разбанен.")
    clear_state(uid)
    bot.send_message(uid, "Действие выполнено.", reply_markup=admin_main_kb())

@bot.message_handler(func=lambda m: m.text == "Список забаненных")
def show_banned_list(message):
    uid = message.from_user.id
    if not (db.is_admin(uid) or db.is_moder(uid)):
        bot.reply_to(message, "Доступ запрещён.")
        return
    banned = db.get_banned_list()
    if not banned:
        bot.send_message(uid, "Список забаненных пуст.")
        return
    texts = []
    for b in banned:
        until = datetime.utcfromtimestamp(b["until"]).strftime("%Y-%m-%d %H:%M:%S") if b["until"] > time.time() else "Перманентный"
        texts.append(f"User: {b['user_id']} | До: {until} | Причина: {b['reason']} | Банер: {b['banner_id']}")
    bot.send_message(uid, "\n".join(texts))