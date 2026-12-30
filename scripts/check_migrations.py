"""The migrations must build exactly the schema the models describe. Runs them on a throwaway database."""
import project_python  # noqa: F401  (first: the packages live in the project's own Python)

import os
import subprocess
import sys
import uuid
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]
ADMIN = os.environ.get("TEST_ADMIN_URL", "postgresql://fitnova@127.0.0.1:5439/postgres")
name = f"fitnova_m_{uuid.uuid4().hex[:10]}"
url = ADMIN.replace("postgresql://", "postgresql+psycopg://").rsplit("/", 1)[0] + f"/{name}"


def alembic(*args):
    r = subprocess.run([sys.executable, "-m", "alembic", "-c", "alembic.ini", *args], cwd=ROOT / "backend",
                       env={**os.environ, "DATABASE_URL": url}, capture_output=True, text=True)
    if r.returncode:
        print(r.stdout + r.stderr)
    return r.returncode


with psycopg.connect(ADMIN, autocommit=True) as c:
    c.execute(f'create database "{name}"')
    try:
        code = alembic("upgrade", "head") or alembic("check") or alembic("downgrade", "base")
    finally:
        c.execute(f'drop database if exists "{name}" with (force)')
print("migrations match the models" if not code else "migrations do not match the models")
sys.exit(code)
