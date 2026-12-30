"""Wearable connectors. A connector reports what is really possible, and never supplies made-up readings.

Google Health API is a web OAuth connection and is implemented here. Apple Health and Android Health Connect keep data on
the phone and can only be read by a native app, so they are listed with that explanation.
"""
import time
from datetime import date, timedelta
from urllib.parse import urlencode

import httpx
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..errors import ApiError
from ..models import DeviceConnection, StepLog, utcnow
from ..security import decrypt_json, encrypt_json, new_token, token_hash

SCOPE = "https://www.googleapis.com/auth/googlehealth.activity_and_fitness.readonly"
TOKEN_URL = "https://oauth2.googleapis.com/token"
CATALOGUE = [
    {"id": "google-health", "name": "Google Health (Fitbit and linked devices)", "kind": "web",
     "note": "Connects through your Google account and reads daily step totals only."},
    {"id": "apple-health", "name": "Apple Health", "kind": "native",
     "note": "Apple only shares Health data with an iPhone app. This web app cannot read it."},
    {"id": "health-connect", "name": "Android Health Connect", "kind": "native",
     "note": "Health Connect only shares data with an Android app. This web app cannot read it."},
]


def google_ready() -> bool:
    s = get_settings()
    return bool(s.google_health_client_id and s.google_health_client_secret)


def redirect_uri() -> str:
    return f"{get_settings().app_url.rstrip('/')}/api/devices/google-health/callback"


def listing(db: Session, user_id) -> list[dict]:
    mine = {c.provider: c for c in db.scalars(select(DeviceConnection).where(DeviceConnection.user_id == user_id))}
    out = []
    for d in CATALOGUE:
        c = mine.get(d["id"])
        if d["kind"] == "native":
            status = "needs_app"
        elif not google_ready():
            status = "not_configured"
        else:
            status = c.status if c and c.status != "authorising" else "not_connected"
        out.append({**d, "status": status, "detail": c.detail if c else "",
                    "last_synced_at": c.last_synced_at.isoformat() if c and c.last_synced_at else None})
    return out


def _row(db: Session, user_id) -> DeviceConnection:
    row = db.scalar(select(DeviceConnection).where(DeviceConnection.user_id == user_id, DeviceConnection.provider == "google-health"))
    if row is None:
        row = DeviceConnection(user_id=user_id, provider="google-health", status="authorising")
        db.add(row)
    return row


def begin_google(db: Session, user_id) -> str:
    if not google_ready():
        raise ApiError(503, "device_not_configured", "Google Health is not set up on this server yet.")
    state, row = new_token(), _row(db, user_id)
    row.state_hash = token_hash(state)
    db.commit()
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
        "client_id": get_settings().google_health_client_id, "redirect_uri": redirect_uri(), "response_type": "code",
        "scope": SCOPE, "access_type": "offline", "prompt": "consent", "state": state})


def _token(form: dict) -> dict:
    s = get_settings()
    try:
        res = httpx.post(TOKEN_URL, data={"client_id": s.google_health_client_id, "client_secret": s.google_health_client_secret, **form}, timeout=15)
        res.raise_for_status()
        return res.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ApiError(502, "device_error", "Google Health did not accept the connection. Please try again.") from exc


def finish_google(db: Session, user_id, code: str, state: str) -> None:
    row = _row(db, user_id)
    if not row.state_hash or row.state_hash != token_hash(state):
        raise ApiError(400, "device_state", "This connection request has expired. Please start again.")
    tokens = _token({"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri()})
    tokens["expires_at"] = time.time() + tokens.get("expires_in", 3600) - 60
    row.secrets, row.state_hash, row.status = encrypt_json(tokens), None, "connected"
    db.commit()
    sync_google(db, user_id, 30)


def parse_steps(payload: dict) -> dict[date, int]:
    out = {}
    for point in payload.get("rollupDataPoints", []):
        day, steps = (point.get("civilStartTime") or {}).get("date"), point.get("steps") or {}
        count = steps.get("countSum", steps.get("count_sum"))
        if day and count is not None:
            out[date(day["year"], day["month"], day["day"])] = int(count)
    return out


def sync_google(db: Session, user_id, days: int = 7, today: date | None = None) -> int:
    row = _row(db, user_id)
    tokens = decrypt_json(row.secrets) if row.secrets else None
    if row.status != "connected" or not tokens:
        raise ApiError(409, "device_disconnected", "Google Health is not connected.")
    if tokens["expires_at"] < time.time():
        fresh = _token({"grant_type": "refresh_token", "refresh_token": tokens.get("refresh_token", "")})
        tokens.update(fresh, expires_at=time.time() + fresh.get("expires_in", 3600) - 60)
        row.secrets = encrypt_json(tokens)
    today = today or utcnow().date()

    def civil(d: date) -> dict:
        return {"date": {"year": d.year, "month": d.month, "day": d.day}}

    try:
        res = httpx.post("https://health.googleapis.com/v4/users/me/dataTypes/steps/dataPoints:dailyRollUp",
                         headers={"Authorization": f"Bearer {tokens['access_token']}"}, timeout=20,
                         json={"range": {"start": civil(today - timedelta(days=days - 1)), "end": civil(today + timedelta(days=1))}, "windowSizeDays": 1})
        res.raise_for_status()
        found = parse_steps(res.json())
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        row.detail = "The last sync did not work."
        db.commit()
        raise ApiError(502, "device_error", "Google Health could not be read. Please try again.") from exc
    db.execute(delete(StepLog).where(StepLog.user_id == user_id, StepLog.source == "google-health", StepLog.day.in_(found)))
    db.add_all(StepLog(user_id=user_id, day=d, steps=n, source="google-health") for d, n in found.items())
    row.last_synced_at, row.detail = utcnow(), ""
    db.commit()
    return len(found)


def disconnect(db: Session, user_id) -> None:
    db.execute(delete(DeviceConnection).where(DeviceConnection.user_id == user_id, DeviceConnection.provider == "google-health"))
    db.commit()
