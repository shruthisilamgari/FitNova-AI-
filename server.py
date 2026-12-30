"""Entry point for hosts that import an app from the project root, such as Vercel. Everywhere else, run uvicorn with --app-dir backend."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "backend"))

from app.main import app as fitnova  # noqa: E402

app = fitnova
