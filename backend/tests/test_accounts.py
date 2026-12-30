import io
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo

import pytest
from conftest import born, browser, onboard, register
from PIL import Image
from sqlalchemy import select, update

from app import security
from app.config import get_settings
from app.models import CycleEntry, Upload, User, UserSession, utcnow
from app.services.cleanup import tidy


def test_register_signs_in_and_hides_secrets(db):
    c = register()
    me = c.get("/api/me").json()
    assert me["age_group"] == "adults" and not me["onboarded"] and me["tier"] == "basic"
    assert "password" not in c.get("/api/me").text
    user = db.scalar(select(User).where(User.email == c.email))
    assert user.password_hash.startswith("$argon2id$")
    cookie = c.cookies.get("fitnova_session")
    assert cookie and not db.scalar(select(UserSession).where(UserSession.token_hash == cookie))


@pytest.mark.parametrize("change,code", [
    ({"age_category": "seniors"}, "age_mismatch"), ({"date_of_birth": born(8), "age_category": "kids"}, "too_young"),
    ({"accept_privacy": False}, "privacy_required"), ({"password": "short"}, "validation"),
    ({"date_of_birth": born(14), "age_category": "teens"}, "guardian_required")])
def test_registration_rules(change, code):
    body = {"email": "rules@example.com", "password": "correct horse 9", "full_name": "A", "date_of_birth": born(30), "age_category": "adults", "accept_privacy": True}
    r = browser().post("/api/auth/register", json={**body, **change})
    assert r.status_code == 422 and r.json()["error"]["code"] == code


def test_passwords_use_strong_argon2id():
    # The other tests hash cheaply to stay fast, so this reads the hash the app makes with its own settings.
    kind, _, cost = security._DUMMY.split("$")[1:4]
    values = dict(x.split("=") for x in cost.split(","))
    assert kind == "argon2id" and int(values["m"]) >= 19456 and int(values["t"]) >= 2


def test_login_logout_and_wrong_password():
    c = register()
    other = browser()
    assert other.post("/api/auth/login", json={"email": c.email, "password": "wrong password"}).status_code == 401
    assert other.post("/api/auth/login", json={"email": c.email.upper(), "password": "correct horse 9"}).status_code == 200
    assert other.get("/api/me").status_code == 200
    other.post("/api/auth/logout")
    assert other.get("/api/me").status_code == 401
    assert c.get("/api/me").status_code == 200, "signing out on one device leaves the other signed in"


def test_login_is_rate_limited():
    c = browser()
    codes = [c.post("/api/auth/login", json={"email": "nobody@example.com", "password": "x" * 12}).status_code for _ in range(12)]
    assert codes[:10] == [401] * 10 and codes[-1] == 429


def test_cross_site_requests_are_refused():
    c = register()
    r = c.post("/api/water", json={"ml": 250}, headers={"x-fitnova": ""})
    assert r.status_code == 403 and r.json()["error"]["code"] == "csrf"


def test_changing_password_ends_other_sessions():
    c = register()
    other = browser()
    other.post("/api/auth/login", json={"email": c.email, "password": "correct horse 9"})
    assert c.post("/api/auth/change-password", json={"current_password": "nope", "new_password": "another good one"}).status_code == 400
    assert c.post("/api/auth/change-password", json={"current_password": "correct horse 9", "new_password": "another good one"}).status_code == 200
    assert c.get("/api/me").status_code == 200 and other.get("/api/me").status_code == 401


def test_guardian_consent_unlocks_guarded_features_for_minors():
    c = onboard(register(age=14))
    assert c.post("/api/ai/chat", json={"message": "How do I do a squat?"}).json()["error"]["code"] == "guardian_needed"
    link = c.consent["demo_link"]
    assert c.consent["sent"] is False, "no email is claimed when SMTP is not configured"
    token = parse_qs(urlparse(link).query)["token"][0]
    parent = browser()
    assert parent.get("/api/auth/consent", params={"token": token}).json()["age"] == 14
    assert parent.post("/api/auth/consent", json={"token": token, "approve": True, "confirm_guardian": False}).status_code == 422
    assert parent.post("/api/auth/consent", json={"token": token, "approve": True, "confirm_guardian": True}).json()["status"] == "granted"
    assert c.post("/api/ai/chat", json={"message": "How do I do a squat?"}).status_code == 200
    assert parent.get("/api/auth/consent", params={"token": token}).json()["status"] == "granted"
    assert parent.post("/api/auth/consent", json={"token": token, "approve": False, "confirm_guardian": False}).json()["status"] == "declined"
    assert c.post("/api/ai/chat", json={"message": "How do I do a squat?"}).status_code == 403, "approval can be withdrawn with the same link"
    assert parent.post("/api/auth/consent", json={"token": "x" * 43, "approve": True, "confirm_guardian": True}).status_code in (404, 410)


def test_minor_cannot_use_own_email_as_guardian():
    r = browser().post("/api/auth/register", json={"email": "kid@example.com", "password": "correct horse 9", "full_name": "K", "date_of_birth": born(12),
                                                   "age_category": "kids", "accept_privacy": True, "guardian": {"name": "Me", "email": "KID@example.com"}})
    assert r.json()["error"]["code"] == "guardian_email"


def test_minors_have_no_weight_or_adult_goals():
    c = register(age=15)
    assert "weight_kg" not in c.get("/api/me").json()["profile"]
    assert c.patch("/api/profile", json={"weight_kg": 50}).json()["error"]["code"] == "weight_not_collected"
    assert c.patch("/api/profile", json={"goals": ["weight"]}).status_code == 422
    assert c.patch("/api/profile", json={"goals": ["fun", "sleep"]}).status_code == 200


def test_profile_persists_across_devices():
    c = register()
    assert c.patch("/api/profile", json={"theme": "dark", "language": "te", "allergies": ["peanut"]}).status_code == 200
    phone = browser()
    phone.post("/api/auth/login", json={"email": c.email, "password": "correct horse 9"})
    p = phone.get("/api/me").json()["profile"]
    assert (p["theme"], p["language"], p["allergies"]) == ("dark", "te", ["peanut"])
    assert c.patch("/api/profile", json={"diet": "carnivore"}).status_code == 422
    assert c.patch("/api/profile", json={"timezone": "Mars/Base"}).status_code == 422


def test_cycle_journal_is_encrypted_and_private(db):
    c, other = register(), register()
    made = c.post("/api/journal", json={"start": "2026-01-03", "pattern": "irregular", "note": "secret words"}).json()
    assert c.get("/api/journal").json()[0]["note"] == "secret words"
    assert other.get("/api/journal").json() == []
    assert other.delete(f"/api/journal/{made['id']}").status_code == 404
    db.expire_all()
    assert all(b"secret words" not in e.payload for e in db.scalars(select(CycleEntry)))


def test_export_and_delete_account(db):
    c = onboard(register())
    c.post("/api/water", json={"ml": 300})
    data = c.get("/api/export").json()
    assert data["account"]["email"] == c.email and data["water_logs"][0]["ml"] == 300 and data["workout_items"]
    assert "argon2" not in c.get("/api/export").text
    assert c.post("/api/auth/delete-account", json={"password": "wrong", "confirm": "DELETE"}).status_code == 400
    assert c.post("/api/auth/delete-account", json={"password": "correct horse 9", "confirm": "DELETE"}).status_code == 200
    assert c.get("/api/me").status_code == 401
    assert db.scalar(select(User).where(User.email == c.email)) is None


def test_demo_accounts_are_marked_and_separate():
    a, b = browser(), browser()
    assert a.post("/api/auth/demo?timezone=Asia/Kolkata").status_code == 201
    b.post("/api/auth/demo")
    me = a.get("/api/me").json()
    assert me["is_demo"] and me["email"] is None and me["tier"] == "premium"
    dash = a.get("/api/dashboard").json()
    assert dash["week"] and dash["challenges"] and dash["recipe"]
    assert a.get("/api/progress?days=30").json()["sessions_done"] > 3
    a.post("/api/water", json={"ml": 999})
    assert all(i["ml"] != 999 for i in b.get("/api/water").json()["items"])


def test_password_reset_needs_email_setup():
    assert browser().post("/api/auth/forgot", json={"email": "a@example.com"}).json()["error"]["code"] == "email_not_configured"


def test_security_headers_and_shell():
    c = browser()
    r = c.get("/api/health")
    assert "default-src 'self'" in r.headers["content-security-policy"] and r.headers["x-content-type-options"] == "nosniff"
    assert c.get("/api/nothing-here").json()["error"]["code"] == "not_found"


def test_changes_made_offline_keep_their_day_and_owner(db):
    c, other = onboard(register()), onboard(register())
    me = c.get("/api/me").json()
    late = datetime.now(timezone.utc) - timedelta(days=2)
    day = late.astimezone(ZoneInfo("Asia/Kolkata")).date().isoformat()
    head = {"Idempotency-Key": "k1", "X-FitNova-At": late.isoformat(), "X-FitNova-Member": me["id"]}
    assert c.post("/api/water", json={"ml": 250}, headers=head).status_code == 201
    assert c.post("/api/water", json={"ml": 250}, headers=head).json() == {"replayed": True}, "a retry is applied once"
    assert c.get("/api/water", params={"day": day}).json()["total"] == 250 and c.get("/api/water").json()["total"] == 0
    mixed = other.post("/api/water", json={"ml": 250}, headers={**head, "Idempotency-Key": "k2"})
    assert mixed.status_code == 401 and other.get("/api/water", params={"day": day}).json()["total"] == 0
    ahead = {"Idempotency-Key": "k3", "X-FitNova-At": (datetime.now(timezone.utc) + timedelta(days=3)).isoformat()}
    c.post("/api/water", json={"ml": 100}, headers=ahead)
    assert c.get("/api/water").json()["total"] == 100, "a clock that runs ahead does not move entries into the future"


def test_old_demo_accounts_and_their_pictures_are_removed(db):
    picture = io.BytesIO()
    Image.new("RGB", (40, 30), "teal").save(picture, "PNG")
    ids = []
    for _ in range(2):
        c = browser()
        assert c.post("/api/auth/demo").status_code == 201
        ids.append(c.get("/api/me").json()["id"])
        r = c.post("/api/uploads", files={"file": ("a.png", picture.getvalue(), "image/png")}, data={"purpose": "vision", "consent": "true"})
        assert r.status_code == 201, r.text
    files = [get_settings().upload_dir / db.scalar(select(Upload.path).where(Upload.user_id == i)) for i in ids]
    assert all(f.exists() for f in files)
    db.execute(update(User).where(User.id == ids[0]).values(created_at=utcnow() - timedelta(days=2)))
    db.commit()
    assert tidy(db) >= 1
    assert [str(i) for i in db.scalars(select(User.id).where(User.id.in_(ids)))] == [ids[1]], "the new demo stays"
    assert [f.exists() for f in files] == [False, True]
