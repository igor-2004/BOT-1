#!/usr/bin/env python3

# coding: utf-8

import logging

from app.config import BOT_TOKEN, CHANNEL_ID

from app.db import init_db

from app.bot_instance import bot

from app import scheduler, handlers  # Импорт handlers для регистрации

logging.basicConfig(level=logging.INFO, format="[%(asctime)s] %(levelname)s: %(message)s")

logger = logging.getLogger("photo_bot")

if __name__ == "__main__":

    if BOT_TOKEN == "PUT_YOUR_BOT_TOKEN_HERE" or CHANNEL_ID == -1001234567890:

        logger.error("Не указан BOT_TOKEN или CHANNEL_ID — заполните конфигурацию в переменных окружения или в коде.")

        raise SystemExit("Заполните BOT_TOKEN и CHANNEL_ID перед запуском.")

    # Инициализация БД и планировщика

    init_db()

    scheduler.start()

    logger.info("Bot started...")

    try:

        bot.infinity_polling()

    except KeyboardInterrupt:

        logger.info("Bot stopped by user.")

    except Exception:

        logger.exception("Bot polling stopped unexpectedly")