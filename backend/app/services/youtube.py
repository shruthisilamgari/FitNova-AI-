"""Link checking and public metadata through YouTube's official oEmbed endpoint. Nothing is downloaded or scraped."""
import re
from urllib.parse import parse_qs, urlparse

import httpx

from ..errors import ApiError

VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be", "www.youtube-nocookie.com"}


def video_id(url: str) -> str:
    parsed = urlparse(url.strip() if "://" in url else f"https://{url.strip()}")
    host, found = (parsed.hostname or "").lower(), ""
    if parsed.scheme in ("http", "https") and host in HOSTS:
        parts = [p for p in parsed.path.split("/") if p]
        if host == "youtu.be" and parts:
            found = parts[0]
        elif parsed.path == "/watch":
            found = parse_qs(parsed.query).get("v", [""])[0]
        elif len(parts) >= 2 and parts[0] in ("shorts", "embed", "live", "v"):
            found = parts[1]
    if not VIDEO_ID.match(found):
        raise ApiError(422, "bad_link", "That does not look like a YouTube video link.")
    return found


def metadata(vid: str) -> dict:
    watch = f"https://www.youtube.com/watch?v={vid}"
    try:
        res = httpx.get("https://www.youtube.com/oembed", params={"url": watch, "format": "json"}, timeout=8)
    except httpx.HTTPError:
        return {"video_id": vid, "found": None, "title": "", "channel": ""}  # YouTube could not be reached
    if res.status_code != 200:
        return {"video_id": vid, "found": False, "title": "", "channel": ""}  # private, removed or not embeddable
    data = res.json()
    return {"video_id": vid, "found": True, "title": data.get("title", "")[:200], "channel": data.get("author_name", "")[:120]}
