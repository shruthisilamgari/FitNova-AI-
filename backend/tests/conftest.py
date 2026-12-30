"""Tests run against real PostgreSQL. Every pytest process gets its own throwaway database, so files can run side by side."""
import hashlib
import os
import tempfile
import uuid
from datetime import date
from pathlib import Path

import psycopg
import pytest
from argon2 import PasswordHasher
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

ADMIN = os.environ.get("TEST_ADMIN_URL", "postgresql://fitnova@127.0.0.1:5439/postgres")
NAME = f"fitnova_t_{uuid.uuid4().hex[:10]}"
os.environ.update(DATABASE_URL=ADMIN.replace("postgresql://", "postgresql+psycopg://").rsplit("/", 1)[0] + f"/{NAME}", UPLOAD_DIR=tempfile.mkdtemp(prefix="fitnova-up-"),
                  SECRET_KEY="test-secret", OLLAMA_BASE_URL="", LOG_LEVEL="WARNING", APP_ENV="development",
                  **{k: "" for k in ("GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY", "SMTP_HOST", "STRIPE_SECRET_KEY",
                                     "GOOGLE_HEALTH_CLIENT_ID", "VAPID_PUBLIC_KEY", "CRON_SECRET", "VIDEO_BASE_URL")})

if os.name == "nt":
    # Windows parks background processes on the slow efficiency cores, which makes the tests several times slower. Opt this process out.
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32")
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.SetProcessInformation(kernel.GetCurrentProcess(), 4, (wintypes.ULONG * 3)(1, 1, 0), 12)  # ProcessPowerThrottling

from fastapi.testclient import TestClient  # noqa: E402

from app import security  # noqa: E402
from app.db import Base, engine, new_session  # noqa: E402
from app.main import app  # noqa: E402
from app.models import RateHit  # noqa: E402
from app.seed.loader import seed_library  # noqa: E402


def template(admin) -> str:
    """The schema and the seeded library, built once per version of the models and seed files, then copied for each process."""
    app_dir = Path(__file__).resolve().parents[1] / "app"
    sources = [app_dir / "models.py", *sorted(p for p in (app_dir / "seed").rglob("*") if p.is_file() and p.suffix != ".pyc")]
    name = "fitnova_tpl_" + hashlib.sha256(b"".join(p.read_bytes() for p in sources)).hexdigest()[:12]
    admin.execute("select pg_advisory_lock(734201)")
    try:
        ready = {n for (n,) in admin.execute("select datname from pg_database where datname like 'fitnova_tpl_%' and datistemplate")}
        if name not in ready:
            admin.execute(f'drop database if exists "{name}" with (force)')
            admin.execute(f'create database "{name}"')
            build = create_engine(os.environ["DATABASE_URL"].rsplit("/", 1)[0] + f"/{name}")
            Base.metadata.create_all(build)
            with Session(build) as db:
                seed_library(db)
                db.commit()
            build.dispose()
            admin.execute(f'alter database "{name}" is_template true')
            for old in ready:
                admin.execute(f'alter database "{old}" is_template false')
                admin.execute(f'drop database "{old}" with (force)')
        admin.execute(f'create database "{NAME}" template "{name}"')
    finally:
        admin.execute("select pg_advisory_unlock(734201)")
    return name


@pytest.fixture(scope="session", autouse=True)
def database():
    with psycopg.connect(ADMIN, autocommit=True) as c:
        template(c)
        c.execute(f'alter database "{NAME}" set synchronous_commit = off')  # throwaway data: no need to wait for the disk
    security._hasher = PasswordHasher(time_cost=1, memory_cost=1024, parallelism=1)  # test_accounts checks the real strength
    yield
    engine().dispose()
    with psycopg.connect(ADMIN, autocommit=True) as c:
        c.execute(f'drop database if exists "{NAME}" with (force)')


def pytest_collection_modifyitems(items):
    """TEST_PART=2/3 runs every third test, starting with the second. scripts/test.py uses it to run the parts side by side."""
    if part := os.environ.get("TEST_PART"):
        n, of = map(int, part.split("/"))
        items[:] = items[n - 1::of]


@pytest.fixture(autouse=True)
def fresh_limits():
    with new_session() as db:
        db.query(RateHit).delete()
        db.commit()


@pytest.fixture
def db():
    with new_session() as session:
        yield session


def browser() -> TestClient:
    return TestClient(app, headers={"x-fitnova": "1"}, base_url="http://localhost")


def born(age: int) -> str:
    today = date.today()
    return date(today.year - age, 1, 1).isoformat()


GROUP = lambda a: "kids" if a <= 12 else "teens" if a <= 19 else "adults" if a <= 59 else "seniors"  # noqa: E731


def register(age=30, **extra):
    c = browser()
    body = {"email": f"u{uuid.uuid4().hex[:12]}@example.com", "password": "correct horse 9", "full_name": "Asha Test", "date_of_birth": born(age),
            "age_category": GROUP(age), "timezone": "Asia/Kolkata", "accept_privacy": True, **extra}
    if age < 18:
        body.setdefault("guardian", {"name": "Parent Test", "email": "parent@example.com"})
    r = c.post("/api/auth/register", json=body)
    assert r.status_code == 201, r.text
    c.email, c.consent = body["email"], r.json()["guardian_request"]
    return c


def onboard(c, **extra):
    r = c.post("/api/onboarding", json={"environments": ["home"], "days": [0, 1, 2, 3, 4, 5, 6], "minutes": 30, "equipment": ["mat"], **extra})
    assert r.status_code == 200, r.text
    return c


def set_tier(c, tier):
    assert c.post("/api/subscription", json={"tier": tier}).status_code == 200


@pytest.fixture
def adult():
    return onboard(register())


@pytest.fixture
def premium():
    c = onboard(register())
    set_tier(c, "premium")
    return c


