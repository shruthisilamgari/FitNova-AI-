"""Which exercises have a demonstration video.

A file at frontend/videos/<category>/<exercise>.mp4 is found by its name. frontend/videos/videos.json can point an exercise
to another file instead, name its maker ("credit"), and mark a file that may not be published yet ("permission": false).
Only files that exist are reported, so the app never shows a player with nothing to play.
"""
import json
import logging
import time
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

from ..config import ROOT, get_settings

log = logging.getLogger("fitnova")
FOLDER = ROOT / "frontend" / "videos"
VIDEO = {".mp4": "video/mp4", ".webm": "video/webm"}
POSTER = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}


@lru_cache(maxsize=1)
def _snapshot(_moment: int) -> tuple[dict, dict]:
    """The settings file and the files that exist, looked up again every few seconds so a new video appears by itself."""
    files = {p.relative_to(FOLDER).as_posix(): p.stat().st_mtime_ns for p in FOLDER.rglob("*")
             if p.suffix.lower() in VIDEO | POSTER and p.is_file() and p.stat().st_size} if FOLDER.is_dir() else {}
    try:
        chosen = json.loads((FOLDER / "videos.json").read_text(encoding="utf-8"))
        chosen = {k: {"video": v} if isinstance(v, str) else v for k, v in chosen.items() if isinstance(v, (str, dict))}
    except FileNotFoundError:
        chosen = {}
    except (ValueError, AttributeError):
        log.error("frontend/videos/videos.json could not be read, so only files with standard names are used")
        chosen = {}
    return chosen, files


def refresh() -> None:
    _snapshot.cache_clear()


def unconfirmed(slug: str) -> bool:
    chosen, _ = _snapshot(int(time.monotonic() // 5))
    return chosen.get(slug, {}).get("permission") is False


def private(name: str) -> bool:
    """Someone else's video that FitNova may not publish yet: it plays while the app is being built, never on the public app."""
    if not get_settings().is_production:
        return False
    chosen, _ = _snapshot(int(time.monotonic() // 5))
    return any(e.get("permission") is False and name.lower() in (str(e.get("video")).lower(), str(e.get("poster")).lower()) for e in chosen.values())


def standard_name(slug: str, areas: list[str]) -> str:
    return f"{areas[0] if areas else 'other'}/{slug}.mp4"


def find(slug: str, areas: list[str]) -> dict | None:
    """The address, type and still picture of an exercise's video, or None while it has no file."""
    chosen, files = _snapshot(int(time.monotonic() // 5))
    entry, stem = chosen.get(slug, {}), standard_name(slug, areas).removesuffix(".mp4")
    if entry.get("permission") is False and get_settings().is_production:
        return None
    credit = {"credit": entry["credit"]} if entry.get("credit") else {}
    base = get_settings().video_base_url.rstrip("/")
    if base:  # files kept elsewhere cannot be checked from here, so only the ones named in videos.json count
        name = entry.get("video", "")
        kind = VIDEO.get(Path(name).suffix.lower())
        poster = f"{base}/{quote(entry['poster'])}" if entry.get("poster") else None
        return {"src": f"{base}/{quote(name)}", "type": kind, "poster": poster, **credit} if kind else None

    def first(named: str | None, endings: dict) -> str | None:
        return next((n for n in ([named] if named else [stem + end for end in endings]) if n in files and Path(n).suffix.lower() in endings), None)

    video = first(entry.get("video"), VIDEO)
    if not video:
        return None
    poster = first(entry.get("poster"), POSTER) or first(None, POSTER)
    return {"src": f"/videos/{quote(video)}?v={files[video]:x}", "type": VIDEO[Path(video).suffix.lower()],
            "poster": f"/videos/{quote(poster)}?v={files[poster]:x}" if poster else None, **credit}
