import time

import threading

import requests

from datetime import datetime, timedelta

from typing import Optional

from .config import MSK_UTC_OFFSET

import logging

from .bot_instance import bot  # Для download_file_bytes

logger = logging.getLogger("photo_bot.utils")

def now_utc() -> datetime:

    return datetime.utcnow()

def now_msk() -> datetime:

    return now_utc() + timedelta(hours=MSK_UTC_OFFSET)

def fetch_internet_msk_time() -> Optional[datetime]:

    try:

        r = requests.get("http://worldtimeapi.org/api/timezone/Europe/Moscow", timeout=10)

        if r.status_code == 200:

            j = r.json()

            unixt = j.get("unixtime")

            if unixt:

                return datetime.utcfromtimestamp(unixt) + timedelta(hours=0)

        logger.warning("worldtimeapi returned status %s", r.status_code)

    except Exception as e:

        logger.exception("fetch_internet_msk_time error: %s", e)

    return None

def seconds_until_next_msk_midnight() -> int:

    internet = fetch_internet_msk_time()

    if internet:

        msk_now = internet + timedelta(hours=MSK_UTC_OFFSET)

        next_midnight = (msk_now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)

        delta = (next_midnight - msk_now).total_seconds()

        return int(delta)

    else:

        msk_now = now_msk()

        next_midnight = (msk_now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)

        return int((next_midnight - msk_now).total_seconds())

def schedule_midnight_cleanup(func):

    def runner():

        try:

            logger.info("Выполняется ночная очистка (00:00 МСК)")

            func()

        except Exception:

            logger.exception("Ошибка во время ночной очистки")

        seconds = seconds_until_next_msk_midnight()

        threading.Timer(seconds, runner).start()

    seconds = seconds_until_next_msk_midnight()

    threading.Timer(seconds, runner).start()

def seconds_to_human(secs: int) -> str:

    if secs <= 0:

        return "0 сек"

    mins, s = divmod(secs, 60)

    h, m = divmod(mins, 60)

    parts = []

    if h:

        parts.append(f"{h} ч")

    if m:

        parts.append(f"{m} м")

    if s and not parts:

        parts.append(f"{s} с")

    return " ".join(parts)

def is_within_working_hours() -> bool:

    msk = now_msk()

    hour = msk.hour

    return 7 <= hour <= 22

def download_file_bytes(file_id: str) -> bytes:

    try:

        file_info = bot.get_file(file_id)

        downloaded_file = bot.download_file(file_info.file_path)

        return downloaded_file

    except Exception as e:

        logger.exception("download_file_bytes error: %s", e)

        return b''