"""FitNova AI web server: the JSON API plus the static Progressive Web App."""
import hashlib
import json
import logging
import re
import threading
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from starlette.exceptions import HTTPException

from .config import ROOT, get_settings
from .db import new_session
from .errors import AlreadyApplied, ApiError
from .services import videos
from .services.ai import providers
from .services.cleanup import every_hour
from .routers import ai, auth, journey, meals, movement, profile, recipes

settings = get_settings()
settings.effective_secret  # refuse to start in production without a secret
logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logging.getLogger("httpx").setLevel("WARNING")  # its request lines would include URLs
log = logging.getLogger("fitnova")
FRONTEND = ROOT / "frontend"



@asynccontextmanager
async def lifespan(_):
    threading.Thread(target=providers.status, daemon=True).start()  # look for local models before the first visitor asks
    threading.Thread(target=every_hour, daemon=True).start()
    yield


app = FastAPI(title="FitNova AI", lifespan=lifespan, version="1.0.0", docs_url=None if settings.is_production else "/api/docs", redoc_url=None,
              openapi_url=None if settings.is_production else "/api/openapi.json")
for module in (auth, profile, recipes, meals, movement, journey, ai):
    app.include_router(module.router)

VIDEO_HOST = "".join(f" {u.scheme}://{u.netloc}" for u in [urlsplit(get_settings().video_base_url)] if u.scheme == "https")
CSP = "; ".join([
    "default-src 'self'", "script-src 'self' 'wasm-unsafe-eval'", "style-src 'self' 'unsafe-inline'",
    f"img-src 'self' data: blob: https://i.ytimg.com{VIDEO_HOST}", f"media-src 'self' blob:{VIDEO_HOST}", "font-src 'self'",
    "connect-src 'self' https://storage.googleapis.com/mediapipe-models/", "worker-src 'self' blob:",
    "frame-src https://www.youtube-nocookie.com", "frame-ancestors 'none'", "base-uri 'self'", "form-action 'self'", "object-src 'none'"])
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


def failure(status: int, code: str, message: str, **extra) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message, **extra}}, status_code=status)


@app.middleware("http")
async def guard(request: Request, call_next):
    path, started = request.url.path, time.perf_counter()
    # Cross-site pages cannot add a custom header without a CORS preflight, which this server never allows.
    if request.method in UNSAFE and path.startswith("/api/") and path not in ("/api/webhooks/stripe", "/api/cron/reminders"):
        if request.headers.get("x-fitnova") != "1":
            return failure(403, "csrf", "This request did not come from the FitNova app.")
    try:
        response = await call_next(request)
    except RuntimeError:
        # The browser left before the answer was ready, which video players do all the time. Nobody is waiting for it.
        if await request.is_disconnected():
            return Response(status_code=499)
        raise
    h = response.headers
    h.setdefault("X-Content-Type-Options", "nosniff")
    h.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    h.setdefault("Permissions-Policy", "camera=(self), microphone=(self), geolocation=(), payment=()")
    if path != "/api/docs":
        h.setdefault("Content-Security-Policy", CSP)
    if settings.is_production:
        h.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    if path.startswith("/api/"):
        h.setdefault("Cache-Control", "no-store")
        # Method, path and timing only. Bodies, query strings and identities are not logged.
        log.info("%s %s %s %.0fms", request.method, re.sub(r"[0-9a-f-]{32,36}", ":id", path), response.status_code,
                 (time.perf_counter() - started) * 1000)
    return response


@app.exception_handler(ApiError)
async def api_error(_, exc: ApiError):
    return failure(exc.status, exc.code, exc.message, **exc.extra)


@app.exception_handler(AlreadyApplied)
async def replayed(_, __):
    return JSONResponse({"replayed": True})


def field_message(e: dict) -> str:
    """A short sentence the interface can show and translate, in place of the validator's own wording."""
    kind, limit = e["type"], (e.get("ctx") or {}).get("min_length")
    if kind == "missing" or e.get("input") in ("", None) or kind == "string_too_short" and limit == 1:
        return "Please fill this in."
    if kind == "string_too_short":
        return "Please use at least 10 characters." if limit == 10 else "This is too short."
    if kind == "string_too_long":
        return "This is too long."
    if kind.startswith(("date", "time")):
        return "Please check this date or time."
    if "email" in e["msg"]:
        return "Please enter a valid email address."
    if kind.startswith(("greater_than", "less_than")):
        return "This number is outside the allowed range."
    if kind.startswith(("int", "float", "decimal")):
        return "Please enter a number."
    return "Please check this answer."


@app.exception_handler(RequestValidationError)
async def invalid(_, exc: RequestValidationError):
    fields = {str(e["loc"][-1]): field_message(e) for e in exc.errors() if e["loc"]}
    return failure(422, "validation", "Please check the highlighted details.", fields=fields)


@app.exception_handler(HTTPException)
async def http_error(_, exc: HTTPException):
    return failure(exc.status_code, "not_found" if exc.status_code == 404 else "http_error", str(exc.detail))


@app.exception_handler(OperationalError)
async def database_down(_, exc: OperationalError):
    log.error("database unavailable: %s", type(exc.orig).__name__)
    return failure(503, "database", "FitNova cannot reach its database right now. Please try again shortly.")


@app.exception_handler(Exception)
async def unexpected(request: Request, exc: Exception):
    ref = uuid.uuid4().hex[:8]
    log.exception("unhandled error %s on %s", ref, request.url.path, exc_info=exc)
    return failure(500, "server_error", "Something went wrong on our side. Please try again.", ref=ref)


@app.get("/api/health", tags=["system"])
def health():
    with new_session() as db:
        db.execute(text("select 1"))
    return {"ok": True}


class Assets(StaticFiles):
    """Static files that revalidate on every load, so a new version reaches people straight away."""

    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers["Cache-Control"] = "no-cache"
        return response


class Videos(StaticFiles):
    """Exercise videos and their still pictures. They are sent as they are, never compressed, so a player can jump to any moment."""

    def lookup_path(self, path: str):
        known = Path(path).suffix.lower() in videos.VIDEO | videos.POSTER
        return super().lookup_path(path) if known and not videos.private(Path(path).as_posix()) else ("", None)

    def file_response(self, full_path, stat_result, scope, status_code=200):
        response = super().file_response(full_path, stat_result, scope, status_code)
        # The app adds the file's own version to the address, so that copy can be kept for as long as the browser likes.
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable" if b"v=" in scope["query_string"] else "no-cache"
        return response


app.mount("/videos", Videos(directory=FRONTEND / "videos", check_dir=False), name="videos")
for folder in ("css", "js", "assets", "vendor", "i18n"):
    app.mount(f"/{folder}", GZipMiddleware(Assets(directory=FRONTEND / folder, check_dir=False), minimum_size=1000), name=folder)


def shell_files() -> list[Path]:
    """Everything the app needs to open offline. Fonts for one script and the camera model load, and are kept, when first used."""
    keep = [p for folder in ("css", "js", "i18n", "assets/icons") for p in (FRONTEND / folder).rglob("*") if p.is_file()]
    return sorted(keep + [p for p in (FRONTEND / "assets" / "fonts").glob("*-latin-?00-*.woff2")])


@app.get("/sw.js", include_in_schema=False)
def service_worker():
    files, digest = shell_files(), hashlib.sha256()
    for p in (*files, FRONTEND / "index.html", FRONTEND / "sw.js"):
        digest.update(p.read_bytes())
    text_ = (FRONTEND / "sw.js").read_text(encoding="utf-8").replace("'__VERSION__'", json.dumps(digest.hexdigest()[:12]))
    text_ = text_.replace("'__FILES__'", json.dumps(["/" + p.relative_to(FRONTEND).as_posix() for p in files]))
    return Response(text_, media_type="text/javascript", headers={"Cache-Control": "no-cache"})


@app.get("/manifest.webmanifest", include_in_schema=False)
def manifest():
    return FileResponse(FRONTEND / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/{path:path}", include_in_schema=False)
def shell(path: str):
    if path.startswith("api/") or "." in path.rsplit("/", 1)[-1]:
        return failure(404, "not_found", "That address does not exist.")
    return FileResponse(FRONTEND / "index.html", headers={"Cache-Control": "no-cache"})
