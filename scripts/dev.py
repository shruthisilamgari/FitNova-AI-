"""Set up and run FitNova AI on this computer: python scripts/dev.py [setup|serve|all|run ...]

setup  create the Python environment, install packages, copy browser libraries, start PostgreSQL, migrate and load the library
serve  start the web server at http://localhost:8010
all    both (the default)
run    a backend command with the project's own Python, for example: python scripts/dev.py run app.worker
"""
import hashlib
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
WINDOWS = os.name == "nt"


def venv_dir() -> pathlib.Path:
    """Windows cannot load compiled libraries from paths over 260 characters, so a deep project folder gets a short one."""
    if WINDOWS and len(str(ROOT)) > 120:
        return pathlib.Path(tempfile.gettempdir()) / ("fitnova-" + hashlib.sha1(str(ROOT).encode()).hexdigest()[:8])
    return ROOT / ".venv"


def python() -> str:
    return str(venv_dir() / ("Scripts/python.exe" if WINDOWS else "bin/python"))


def run(*args, cwd=ROOT):
    subprocess.run(args, cwd=cwd, check=True)


def uses_dev_database() -> bool:
    env = ROOT / ".env"
    line = os.environ.get("DATABASE_URL", "") + (env.read_text(encoding="utf-8") if env.exists() else "")
    return "DATABASE_URL=" not in "\n" + line and not os.environ.get("DATABASE_URL") or ":5439/" in line


def setup():
    if not pathlib.Path(python()).exists():
        run(sys.executable, "-m", "venv", str(venv_dir()))
    wanted = hashlib.sha1((ROOT / "requirements.txt").read_bytes() + (ROOT / "requirements-dev.txt").read_bytes()).hexdigest()
    stamp = venv_dir() / "fitnova-requirements"
    if not stamp.exists() or stamp.read_text() != wanted:  # skip the slow step when nothing changed
        run(python(), "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", "requirements-dev.txt")
        stamp.write_text(wanted)
    if not (ROOT / "frontend/vendor/mediapipe/vision_bundle.mjs").exists() and shutil.which("npm"):
        npm = shutil.which("npm")
        run(npm, "install", "--no-audit", "--no-fund", "--loglevel=error")
        run(shutil.which("node"), "scripts/vendor.mjs")
    prepare_database()
    run(python(), "-m", "alembic", "-c", "alembic.ini", "upgrade", "head", cwd=ROOT / "backend")
    run(python(), "-m", "app.seed.loader", cwd=ROOT / "backend")


def prepare_database():
    if uses_dev_database():
        run(sys.executable, "scripts/dev_db.py", "start")


def serve():
    prepare_database()
    run(python(), "-m", "uvicorn", "app.main:app", "--app-dir", "backend", "--port", os.environ.get("PORT", "8010"),
        "--timeout-graceful-shutdown", "5")


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what == "run":
        prepare_database()
        sys.exit(subprocess.run([python(), "-m", *sys.argv[2:]], cwd=ROOT / "backend").returncode)
    if what in ("setup", "all"):
        setup()
    if what in ("serve", "all"):
        try:
            serve()
        except KeyboardInterrupt:
            pass
