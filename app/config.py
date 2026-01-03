import os

from typing import Optional

BOT_TOKEN: str = os.environ.get("BOT_TOKEN", "8073733884:AAEKzhcC_Rjy3_1SnxvpMIIiWfcd5YAOjos")

CHANNEL_ID: int = int(os.environ.get("CHANNEL_ID", "-1001958513038"))

DB_PATH: str = os.environ.get("DB_PATH", "bot_database.db")

USE_OVERLAY_ON_IMAGE: bool = True

SEND_COOLDOWN_SECONDS: int = 30 * 60  # 30 минут

ADMIN_VIEW_CLEAN_DAYS: int = 2

MSK_UTC_OFFSET: int = 3

DB_CLEANUP_DAYS: int = 30

CHANNEL_LINK: str = "https://t.me/Crash_russia_48"  # Замените на реальную ссылку, e.g., https://t.me/+invite_link или @channel_username

# Новое: Список начальных админов (user_id), добавляются при инициализации БД

ADMIN_IDS: list[int] = [int(id.strip()) for id in os.environ.get("ADMIN_IDS", "1184497918").split(",") if id.strip()]