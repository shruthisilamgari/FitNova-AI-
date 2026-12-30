import hashlib
import hmac
import io
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from conftest import browser, onboard, register, set_tier
from PIL import Image
from sqlalchemy import select

from app.config import get_settings
from app.models import MealReminder, PushSubscription, ReminderEvent, Subscription, UploadBlob, User, WorkoutSession
from app.services import push


def picture(size=(900, 600), fmt="JPEG", exif=None) -> bytes:
    buf = io.BytesIO()
    Image.effect_noise(size, 60).convert("RGB").save(buf, fmt, **({"exif": exif} if exif else {}))
    return buf.getvalue()


def send(c, data, name="meal.jpg", purpose="meal", consent="true", mime="image/jpeg"):
    return c.post("/api/uploads", files={"file": (name, data, mime)}, data={"purpose": purpose, "consent": consent})


def test_upload_is_cleaned_private_and_deletable(premium):
    exif = Image.Exif()
    exif[0x010E] = "secret location"
    r = send(premium, picture(size=(3000, 1500), exif=exif))
    assert r.status_code == 201, r.text
    up = r.json()
    assert up["width"] == 2048 and up["bytes"] < up["received"]
    file = premium.get(up["url"])
    assert file.headers["content-type"] == "image/webp" and b"secret location" not in file.content
    assert onboard(register()).get(up["url"]).status_code == 404 and browser().get(up["url"]).status_code == 401
    premium.delete(f"/api/uploads/{up['id']}")
    assert premium.get(up["url"]).status_code == 404
    assert premium.get("/api/uploads").json()["usage"]["used_today"] == up["received"], "deleting does not refund the daily allowance"


def test_pictures_can_live_in_the_database(premium, db, monkeypatch):
    monkeypatch.setattr(get_settings(), "upload_store", "database")
    on_disk = len(list(get_settings().upload_dir.rglob("*.webp")))
    up = send(premium, picture()).json()
    assert db.get(UploadBlob, up["id"]) and len(list(get_settings().upload_dir.rglob("*.webp"))) == on_disk
    got = premium.get(up["url"])
    assert got.status_code == 200 and got.headers["content-type"] == "image/webp" and len(got.content) == up["bytes"]
    premium.delete(f"/api/uploads/{up['id']}")
    db.expire_all()
    assert db.get(UploadBlob, up["id"]) is None and premium.get(up["url"]).status_code == 404


def test_upload_rules(premium):
    assert send(premium, picture(), consent="false").json()["error"]["code"] == "consent_required"
    assert send(premium, b"<svg onload=alert(1)>", name="x.jpg").status_code == 415
    assert send(premium, picture(fmt="GIF"), name="x.jpg").status_code == 415
    assert send(premium, b"").json()["error"]["code"] == "empty_file"


def test_daily_quota_is_enforced_even_in_parallel(premium, monkeypatch):
    data = picture((400, 300))
    assert get_settings().daily_upload_bytes == 1_220_000_000
    monkeypatch.setattr(get_settings(), "daily_upload_bytes", len(data) * 3 + 10)
    with ThreadPoolExecutor(6) as pool:
        codes = sorted(pool.map(lambda _: send(premium, data).status_code, range(6)))
    assert codes == [201] * 3 + [413] * 3
    assert premium.get("/api/uploads").json()["usage"]["left_today"] == 10


def test_plan_gates(adult):
    for path in ("/api/vision", "/api/reviews", "/api/form-checks", "/api/progress/report.csv"):
        r = adult.get(path)
        assert r.status_code == 402 and r.json()["error"]["plan"], path
    set_tier(adult, "advanced")
    assert adult.get("/api/reviews").status_code == 200 and adult.get("/api/vision").status_code == 402
    set_tier(adult, "premium")
    assert adult.get("/api/vision").status_code == 200


def test_plan_change_without_payments_is_marked_as_test(adult):
    assert adult.post("/api/subscription", json={"tier": "premium"}).json() == {"tier": "premium", "mode": "test"}
    assert adult.get("/api/subscription").json()["payments"] == "test"


def test_with_stripe_only_a_signed_webhook_upgrades(adult, db, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "stripe_secret_key", "sk_test_x")
    monkeypatch.setattr(s, "stripe_webhook_secret", "whsec_x")
    monkeypatch.setattr("app.services.payments.checkout", lambda user, tier: "https://checkout.stripe.com/x")
    assert adult.post("/api/subscription", json={"tier": "premium"}).json() == {"checkout_url": "https://checkout.stripe.com/x"}
    assert adult.get("/api/subscription").json()["tier"] == "basic"
    user = db.scalar(select(User).where(User.email == adult.email))
    body = json.dumps({"type": "checkout.session.completed", "data": {"object": {
        "client_reference_id": str(user.id), "payment_status": "paid", "subscription": "sub_1", "metadata": {"tier": "premium"}}}}).encode()
    stamp = str(int(time.time()))
    good = hmac.new(b"whsec_x", f"{stamp}.".encode() + body, hashlib.sha256).hexdigest()
    post = lambda sig, t=stamp: browser().post("/api/webhooks/stripe", content=body, headers={"stripe-signature": f"t={t},v1={sig}"})  # noqa: E731
    assert post("0" * 64).status_code == 400 and post(good, str(int(stamp) - 900)).status_code == 400
    assert adult.get("/api/subscription").json()["tier"] == "basic"
    assert post(good).status_code == 200
    assert adult.get("/api/subscription").json() | {"usage": 0, "started_at": 0} == {"tier": "premium", "mode": "live", "started_at": 0, "payments": "stripe_test", "usage": 0}
    assert db.get(Subscription, user.id)


def test_challenge_from_join_to_badge(adult, db):
    joined = adult.post("/api/challenges/home-cook/join").json()
    assert adult.post("/api/challenges/home-cook/join").status_code == 409
    assert adult.post("/api/challenges/yoga-21/join").status_code == 402
    ticked = adult.put(f"/api/enrolments/{joined['id']}/today", json={"done": True}).json()
    assert ticked["done"] == 1 and adult.put(f"/api/enrolments/{joined['id']}/today", json={"done": True}).json()["done"] == 1
    assert adult.put(f"/api/enrolments/{joined['id']}/today", json={"done": False}).json()["done"] == 0
    from app.models import ChallengeCheckin, Enrolment
    e = db.get(Enrolment, joined["id"])
    db.add_all(ChallengeCheckin(enrolment_id=e.id, day=e.started_on - timedelta(days=n)) for n in range(1, 10))
    db.commit()
    assert adult.put(f"/api/enrolments/{joined['id']}/today", json={"done": True}).json()["earned"] == "Home Chef"
    assert adult.get("/api/challenges").json()["badges"][0]["title"] == "Home Chef"
    assert adult.get("/api/notifications").json()["unread"] == 1


def test_vision_board(premium):
    assert premium.get("/api/vision").json()["cards"] == []
    card = premium.post("/api/vision/cards", json={"kind": "goal", "category": "sport", "text": "Learn to swim"}).json()
    moved = premium.patch(f"/api/vision/cards/{card['id']}", json={"x": 40.5, "y": 20, "done": True}).json()
    assert (moved["x"], moved["y"], moved["done"]) == (40.5, 20, True)
    up = send(premium, picture((300, 300)), purpose="vision").json()
    assert premium.post("/api/vision/cards", json={"kind": "image", "upload_id": up["id"]}).status_code == 201
    assert premium.post("/api/vision/cards", json={"kind": "note", "text": " "}).status_code == 422
    premium.patch("/api/vision", json={"title": "2027", "background": "mint"})
    board = premium.get("/api/vision").json()
    assert board["title"] == "2027" and len(board["cards"]) == 2 and [j["months"] for j in board["journey"]] == [3, 6]
    other = onboard(register())
    set_tier(other, "premium")
    assert other.patch(f"/api/vision/cards/{card['id']}", json={"x": 1}).status_code == 404


def test_dashboard_bloom_fills_only_from_real_logs(adult):
    assert set(adult.get("/api/dashboard").json()["bloom"].values()) == {0}
    adult.post("/api/water", json={"ml": 750})
    adult.put("/api/checkin", json={"energy": 4, "mood": "good"})
    adult.post("/api/activity", json={"sport": "walking", "minutes": 25})
    b = adult.get("/api/dashboard").json()["bloom"]
    assert b == {"move": 1.0, "meals": 0, "water": 0.5, "challenge": 0, "learn": 0, "checkin": 1.0}


def test_push_reminders_fire_once_at_local_time(adult, db, monkeypatch):
    user = db.scalar(select(User).where(User.email == adult.email))
    s = get_settings()
    for k in ("vapid_public_key", "vapid_private_key", "vapid_subject"):
        monkeypatch.setattr(s, k, "x")
    monkeypatch.setattr(s, "cron_secret", "tick")
    now = datetime.now(timezone.utc)
    user.profile.timezone, user.profile.notify_browser = "UTC", True
    for r in db.scalars(select(MealReminder).where(MealReminder.user_id == user.id)):
        r.enabled = r.slot == "lunch"
        if r.slot == "lunch":
            r.at = now.time().replace(second=0, microsecond=0, tzinfo=None)
    db.add(PushSubscription(user_id=user.id, endpoint="https://push.example/1", keys={"p256dh": "a", "auth": "b"}))
    db.commit()
    sent = []
    monkeypatch.setattr(push, "send", lambda d, uid, payload: sent.append(payload) or 1)
    assert browser().post("/api/cron/reminders").status_code == 403
    tick = lambda: browser().post("/api/cron/reminders", headers={"authorization": "Bearer tick"}).json()["sent"]  # noqa: E731
    assert tick() == 1 and tick() == 0 and sent[0]["title"] == "Lunch"
    event = db.scalar(select(ReminderEvent).where(ReminderEvent.user_id == user.id))
    event.status, event.snooze_until = "snoozed", now - timedelta(minutes=1)
    db.commit()
    assert tick() == 1 and tick() == 0


def test_every_page_of_the_demo_loads():
    c = browser()
    c.post("/api/auth/demo?timezone=Asia/Kolkata")
    for path in ("me", "dashboard", "workouts", "exercises", "meal-plan", "meals", "water", "reminders", "recipes/books", "activity", "devices", "progress",
                 "reviews", "challenges", "vision", "uploads", "subscription", "notifications", "shopping", "ai/conversations", "ai/video", "ai/status", "form-checks", "journal", "meta"):
        assert c.get(f"/api/{path}").status_code == 200, path


@pytest.mark.parametrize("path", ["dashboard", "workouts", "meals", "water", "uploads", "vision", "export", "journal", "ai/conversations"])
def test_everything_needs_sign_in(path):
    assert browser().get(f"/api/{path}").status_code == 401


def test_unfinished_onboarding_has_no_schedule(db):
    c = register()
    assert c.get("/api/workouts").json()["sessions"] == []
    assert not db.scalar(select(WorkoutSession).join(User, User.id == WorkoutSession.user_id).where(User.email == c.email))
