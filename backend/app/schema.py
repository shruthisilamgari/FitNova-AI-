"""Brings the database up to the latest migration and loads the library, for hosts without a start command such as Vercel.

Docker does the same with `alembic upgrade head && python -m app.seed.loader` before starting the server.
"""
import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, select, text

from . import models  # noqa: F401  (registers every table)
from .db import Base, engine, new_session

log = logging.getLogger("fitnova.schema")
LOCK = 734202  # a PostgreSQL advisory lock, so only one instance migrates at a time


def _config() -> Config:
    return Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))


def _library_empty(connection) -> bool:
    return connection.scalar(select(models.Exercise.slug).limit(1)) is None


def _is_current(head: str) -> bool:
    with engine().connect() as connection:
        if MigrationContext.configure(connection).get_current_revision() != head:
            return False
        return not _library_empty(connection)


def ensure_schema() -> None:
    config = _config()
    head = ScriptDirectory.from_config(config).get_current_head()
    if _is_current(head):
        return
    with engine().connect() as lock:
        lock.execute(text("select pg_advisory_lock(:key)"), {"key": LOCK})
        try:
            with engine().connect() as connection:
                current = MigrationContext.configure(connection).get_current_revision()
                tables = set(inspect(connection).get_table_names())
            if current is None and tables & set(Base.metadata.tables):
                # Tables were made without Alembic. Add the missing ones and record the latest version.
                log.warning("database has FitNova tables but no migration version; creating the missing tables")
                Base.metadata.create_all(engine(), checkfirst=True)
                command.stamp(config, "head")
            elif current != head:
                log.info("migrating database from %s to %s", current, head)
                command.upgrade(config, "head")
            with engine().connect() as connection:
                reseed = current != head or _library_empty(connection)
            if reseed:
                from .seed.loader import seed_library
                with new_session() as db:
                    log.info("library loaded: %s", seed_library(db))
        finally:
            lock.execute(text("select pg_advisory_unlock(:key)"), {"key": LOCK})
            lock.commit()
