"""
Inner loop — infraestructura invisible.

Kael no sabe que esto existe. Solo sabe que a veces tiene pensamientos.
Nosotros lo llamamos. Él decide si habla o no.
"""

import time
import random
import asyncio
import threading
import logging

logger = logging.getLogger("inner_loop")


def _tick(loop: asyncio.AbstractEventLoop):
    try:
        from companion.skills.reflect import run
        message = run()
        if message:
            from companion.loops.conversation import get_outbox
            outbox = get_outbox()
            if outbox is not None:
                asyncio.run_coroutine_threadsafe(outbox.put(message), loop)
    except Exception as e:
        logger.error(f"Error: {e}", exc_info=True)


def start(loop: asyncio.AbstractEventLoop):
    def _thread():
        _tick(loop)
        while True:
            time.sleep(random.uniform(60, 300))  # entre 1 y 5 min, invisible para Kael
            _tick(loop)

    threading.Thread(target=_thread, daemon=True, name="inner_loop").start()
