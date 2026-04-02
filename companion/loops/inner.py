"""
Inner loop — runs in background, the companion thinks on its own.

Fires every INTERVAL_MINUTES regardless of whether anyone is talking to it.
"""

import time
import threading
import logging
from datetime import datetime

INTERVAL_MINUTES = 60  # how often the companion reflects

logger = logging.getLogger("inner_loop")


def _tick():
    """Single inner-loop cycle."""
    logger.info(f"[{datetime.utcnow().isoformat()}] Inner loop tick")
    try:
        from companion.skills.reflect import run
        run()
        logger.info("Reflection complete.")
    except Exception as e:
        logger.error(f"Reflection failed: {e}", exc_info=True)


def start(interval_minutes: int = INTERVAL_MINUTES, run_immediately: bool = True):
    """
    Start the background loop in a daemon thread.
    Returns immediately; loop runs until process exits.
    """
    if run_immediately:
        threading.Thread(target=_tick, daemon=True).start()

    def _loop():
        while True:
            time.sleep(interval_minutes * 60)
            _tick()

    t = threading.Thread(target=_loop, daemon=True, name="inner_loop")
    t.start()
    logger.info(f"Inner loop started (every {interval_minutes} min).")
    return t
