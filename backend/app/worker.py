"""Run `python -m app.worker` next to the web server to deliver reminders while members have FitNova closed."""
import logging
import time

from .db import new_session
from .services import push

if __name__ == "__main__":
    logging.basicConfig(level="INFO", format="%(asctime)s %(name)s %(message)s")
    log = logging.getLogger("fitnova.worker")
    if not push.configured():
        raise SystemExit("Web Push is not configured. Run `python scripts/make_vapid_keys.py` and add the keys to .env.")
    log.info("reminder worker started")
    while True:
        try:
            with new_session() as db:
                if sent := push.run_due(db):
                    log.info("sent %s reminders", sent)
        except Exception:
            log.exception("reminder pass failed")
        time.sleep(60 - time.time() % 60)
