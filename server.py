"""Entry point for hosts that import an app from the project root, such as Vercel. Everywhere else, run uvicorn with --app-dir backend."""
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))

from app.main import app as fitnova  # noqa: E402
from app.schema import ensure_schema  # noqa: E402

try:
    # Vercel has no start command to run the migrations, so each new instance checks the tables before serving.
    ensure_schema()
except Exception:
    logging.getLogger("fitnova.schema").exception("could not prepare the database; requests that need it will fail")

app = fitnova
