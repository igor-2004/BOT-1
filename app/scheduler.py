import logging

from .utils import schedule_midnight_cleanup

from .db import cleanup_admin_view_older_than, cleanup_old_submissions

from .config import ADMIN_VIEW_CLEAN_DAYS, DB_CLEANUP_DAYS

logger = logging.getLogger("photo_bot.scheduler")

def start():

    # Планируем очистку admin_view

    schedule_midnight_cleanup(lambda: cleanup_admin_view_older_than(ADMIN_VIEW_CLEAN_DAYS))

    # Планируем очистку старых submissions

    schedule_midnight_cleanup(lambda: cleanup_old_submissions(DB_CLEANUP_DAYS))

    logger.info("Scheduler started: cleanups scheduled.")