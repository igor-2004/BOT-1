import sqlite3
import time
import random
import logging
from typing import Optional, List
from .config import DB_PATH, ADMIN_VIEW_CLEAN_DAYS

logger = logging.getLogger("photo_bot.db")

def init_db(path: str = DB_PATH):
    conn = sqlite3.connect(path)
    c = conn.cursor()
    c.execute(
        """
    CREATE TABLE IF NOT EXISTS submissions (
        id INTEGER PRIMARY KEY,
        user_id INTEGER,
        username TEXT,
        type TEXT,
        created_at INTEGER,
        channel_message_id INTEGER,
        channel_file_index INTEGER
    )
    """
    )

    c.execute(
        """
    CREATE TABLE IF NOT EXISTS bans (
        id INTEGER PRIMARY KEY,
        until_timestamp INTEGER,
        reason TEXT,
        banner_id INTEGER
    )
    """
    )

    c.execute(
        """
    CREATE TABLE IF NOT EXISTS admins (
        user_id INTEGER PRIMARY KEY
    )
    """
    )

    c.execute(
        """
    CREATE TABLE IF NOT EXISTS moderators (
        user_id INTEGER PRIMARY KEY
    )
    """
    )

    c.execute(
        """
    CREATE TABLE IF NOT EXISTS admin_view (
        row_id INTEGER PRIMARY KEY AUTOINCREMENT,
        internal_id INTEGER,
        user_id INTEGER,
        username TEXT,
        channel_message_id INTEGER,
        created_at INTEGER
    )
    """
    )

    conn.commit()

    # Добавляем начальных админов из config, если они не существуют
    from .config import ADMIN_IDS
    for admin_id in ADMIN_IDS:
        add_admin(admin_id, path)

    conn.close()


def _generate_internal_id(conn: sqlite3.Connection) -> int:
    c = conn.cursor()
    while True:
        candidate = random.randint(100000, 999999)
        c.execute("SELECT 1 FROM submissions WHERE id=?", (candidate,))
        if not c.fetchone():
            return candidate


def save_submission(user_id: int, username: str, _type: str, channel_message_id: int, channel_file_index: int, db_path: str = DB_PATH) -> int:
    now_ts = int(time.time())
    conn = sqlite3.connect(db_path)
    try:
        internal_id = _generate_internal_id(conn)
        c = conn.cursor()
        c.execute(
            "INSERT INTO submissions(id, user_id, username, type, created_at, channel_message_id, channel_file_index) VALUES(?,?,?,?,?,?,?)",
            (internal_id, user_id, username or "", _type, now_ts, channel_message_id, channel_file_index),
        )
        c.execute(
            "INSERT INTO admin_view(internal_id, user_id, username, channel_message_id, created_at) VALUES(?,?,?,?,?)",
            (internal_id, user_id, username or "", channel_message_id, now_ts),
        )
        conn.commit()
        return internal_id
    finally:
        conn.close()

def get_last_submission_time(user_id: int, db_path: str = DB_PATH) -> Optional[int]:
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("SELECT created_at FROM submissions WHERE user_id=? ORDER BY created_at DESC LIMIT 1", (user_id,))
    r = c.fetchone()
    conn.close()
    return r[0] if r else None


def is_banned(user_id: int, db_path: str = DB_PATH) -> bool:
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    now_ts = int(time.time())
    c.execute("SELECT until_timestamp FROM bans WHERE id=?", (user_id,))
    row = c.fetchone()
    conn.close()
    if not row:
        return False
    return row[0] > now_ts


def ban_user_by_userid(user_id: int, days: int, reason: str, banner_id: int, db_path: str = DB_PATH):
    until = int(time.time()) + days * 24 * 3600
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO bans(id, until_timestamp, reason, banner_id) VALUES(?,?,?,?)", (user_id, until, reason, banner_id))
    conn.commit()
    conn.close()


def unban_user(user_id: int, db_path: str = DB_PATH):
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("DELETE FROM bans WHERE id=?", (user_id,))
    conn.commit()
    conn.close()


def get_banned_list(db_path: str = DB_PATH) -> List[dict]:
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("SELECT id, until_timestamp, reason, banner_id FROM bans")
    rows = c.fetchall()
    conn.close()
    res = []
    for r in rows:
        res.append({"user_id": r[0], "until": r[1], "reason": r[2], "banner_id": r[3]})
    return res


def cleanup_admin_view_older_than(days: int = ADMIN_VIEW_CLEAN_DAYS, db_path: str = DB_PATH) -> int:
    cutoff = int(time.time()) - days * 24 * 3600
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("DELETE FROM admin_view WHERE created_at < ?", (cutoff,))
    deleted = c.rowcount
    conn.commit()
    conn.close()
    return deleted


def cleanup_old_submissions(days: int = 30, db_path: str = DB_PATH) -> int:
    cutoff = int(time.time()) - days * 24 * 3600
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("DELETE FROM submissions WHERE created_at < ?", (cutoff,))
    deleted = c.rowcount
    conn.commit()
    conn.close()
    return deleted


# Admins and moderators

def is_admin(user_id: int, db_path: str = DB_PATH) -> bool:
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("SELECT 1 FROM admins WHERE user_id=?", (user_id,))
    res = bool(c.fetchone())
    conn.close()
    return res


def is_moder(user_id: int, db_path: str = DB_PATH) -> bool:
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("SELECT 1 FROM moderators WHERE user_id=?", (user_id,))
    res = bool(c.fetchone())
    conn.close()
    return res


def add_admin(user_id: int, db_path: str = DB_PATH):
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO admins(user_id) VALUES(?)", (user_id,))
    conn.commit()
    conn.close()


def remove_admin(user_id: int, db_path: str = DB_PATH):
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("DELETE FROM admins WHERE user_id=?", (user_id,))
    conn.commit()
    conn.close()


def add_moder(user_id: int, db_path: str = DB_PATH):
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO moderators(user_id) VALUES(?)", (user_id,))
    conn.commit()
    conn.close()


def remove_moder(user_id: int, db_path: str = DB_PATH):
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("DELETE FROM moderators WHERE user_id=?", (user_id,))
    conn.commit()
    conn.close()


# Списки

def get_admins_list(db_path: str = DB_PATH) -> List[int]:
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("SELECT user_id FROM admins")
    rows = c.fetchall()
    conn.close()
    return [r[0] for r in rows]


def get_moders_list(db_path: str = DB_PATH) -> List[int]:
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("SELECT user_id FROM moderators")
    rows = c.fetchall()
    conn.close()
    return [r[0] for r in rows]


# Поиски user_id

def get_user_id_by_username(username: str, db_path: str = DB_PATH) -> Optional[int]:
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("SELECT user_id FROM submissions WHERE username=? LIMIT 1", (username,))
    row = c.fetchone()
    conn.close()
    return row[0] if row else None


def get_user_id_by_channel_message_id(mid: int, db_path: str = DB_PATH) -> Optional[int]:
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("SELECT user_id FROM submissions WHERE channel_message_id=? LIMIT 1", (mid,))
    row = c.fetchone()
    conn.close()
    return row[0] if row else None


def get_user_id_by_internal_id(internal_id: int, db_path: str = DB_PATH) -> Optional[int]:
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("SELECT user_id FROM submissions WHERE id=? LIMIT 1", (internal_id,))
    row = c.fetchone()
    conn.close()
    return row[0] if row else None