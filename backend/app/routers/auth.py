from datetime import date, timedelta
from typing import Literal
from zoneinfo import available_timezones

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, select

from ..config import get_settings
from ..deps import COOKIE, Db, Me, client_ip, local_now, rate_limit
from ..errors import ApiError
from ..models import (
    EmailToken, GuardianConsent, MealReminder, Profile, Subscription, Upload, User, UserSession, utcnow,
)
from ..security import hash_password, new_token, token_hash, verify_password
from ..services import mailer, storage
from ..services.ages import ADULT_AGE, MIN_AGE, age_on, group_for
from ..services.meals import DEFAULT_TIMES

router = APIRouter(prefix="/api/auth", tags=["auth"])
SESSION_DAYS = 30
Lang = Literal["en", "hi", "te", "fr", "es"]


class Guardian(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr


class Register(BaseModel):
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    full_name: str = Field(min_length=1, max_length=120)
    date_of_birth: date
    age_category: Literal["kids", "teens", "adults", "seniors"]
    language: Lang = "en"
    timezone: str = "UTC"
    guardian: Guardian | None = None
    accept_privacy: bool


class Login(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


def start_session(db, user: User, request: Request, response: Response, days: float = SESSION_DAYS) -> None:
    token = new_token()
    db.add(UserSession(user_id=user.id, token_hash=token_hash(token), expires_at=utcnow() + timedelta(days=days),
                       user_agent=request.headers.get("user-agent", "")[:200]))
    db.commit()
    response.set_cookie(COOKIE, token, max_age=int(days * 86400), httponly=True, samesite="lax",
                        secure=get_settings().is_production, path="/")


def create_user(db, *, email: str, password: str, full_name: str, dob: date, language="en", tz="UTC", demo=False) -> User:
    user = User(email=email.lower(), password_hash=hash_password(password), date_of_birth=dob, is_demo=demo)
    user.profile = Profile(full_name=full_name.strip(), language=language,
                           timezone=tz if tz in available_timezones() else "UTC")
    db.add(user)
    db.flush()
    db.add(Subscription(user_id=user.id))
    db.add_all(MealReminder(user_id=user.id, slot=slot, at=at) for slot, at in DEFAULT_TIMES.items())
    return user


def one_time_link(db, user: User, purpose: str, path: str, days: int) -> str:
    db.execute(delete(EmailToken).where(EmailToken.user_id == user.id, EmailToken.purpose == purpose))
    token = new_token()
    db.add(EmailToken(user_id=user.id, purpose=purpose, token_hash=token_hash(token),
                      expires_at=utcnow() + timedelta(days=days)))
    return f"{get_settings().app_url.rstrip('/')}{path}?token={token}"


def deliver(to: str, subject: str, text: str, link: str) -> dict:
    """Without SMTP the link is returned to the screen in development only, labelled as demo mode."""
    if mailer.send(to, subject, f"{text}\n\n{link}\n\nFitNova AI"):
        return {"sent": True}
    return {"sent": False, "demo_link": None if get_settings().is_production else link}


def ask_guardian(db, user: User, guardian: Guardian) -> dict:
    db.merge(GuardianConsent(user_id=user.id, guardian_name=guardian.name, guardian_email=guardian.email.lower(),
                             status="pending", requested_at=utcnow(), decided_at=None))
    link = one_time_link(db, user, "guardian", "/consent", 14)
    db.commit()
    return deliver(guardian.email, "Your approval is needed for a FitNova AI account",
                   f"Hello {guardian.name},\n\n{user.profile.full_name} has signed up for FitNova AI, a wellness app, and listed "
                   "you as their parent or guardian. Please read what the app does and choose whether to approve it:", link)


@router.post("/register", status_code=201)
def register(body: Register, request: Request, response: Response, db: Db):
    rate_limit(f"register:{client_ip(request)}", 20, 3600)
    if not body.accept_privacy:
        raise ApiError(422, "privacy_required", "Please read and accept the privacy notice to create an account.")
    age = age_on(body.date_of_birth, local_now(body.timezone).date())
    group = group_for(age)
    if age < MIN_AGE:
        raise ApiError(422, "too_young", "FitNova AI is for people aged 10 and over.")
    if group is None:
        raise ApiError(422, "date_of_birth", "Please check your date of birth.")
    if group != body.age_category:
        raise ApiError(422, "age_mismatch", "That date of birth does not match the age group you chose.", group=group)
    if age < ADULT_AGE and body.guardian is None:
        raise ApiError(422, "guardian_required", "Please add a parent or guardian so we can ask for their approval.")
    if body.guardian and body.guardian.email.lower() == body.email.lower():
        raise ApiError(422, "guardian_email", "Your guardian's email must be different from yours.")
    if db.scalar(select(User.id).where(User.email == body.email.lower())):
        raise ApiError(409, "email_taken", "An account with this email already exists. Try signing in.")
    user = create_user(db, email=body.email, password=body.password, full_name=body.full_name,
                       dob=body.date_of_birth, language=body.language, tz=body.timezone)
    consent = ask_guardian(db, user, body.guardian) if age < ADULT_AGE else None
    start_session(db, user, request, response)
    return {"ok": True, "guardian_request": consent}


@router.post("/login")
def login(body: Login, request: Request, response: Response, db: Db):
    rate_limit(f"login:{client_ip(request)}", 30, 900)
    rate_limit(f"login:{body.email.lower()}", 10, 900)
    user = db.scalar(select(User).where(User.email == body.email.lower(), User.is_demo.is_(False)))
    if not verify_password(body.password, user.password_hash if user else None):
        raise ApiError(401, "bad_login", "That email and password do not match.")
    start_session(db, user, request, response)
    return {"ok": True}


@router.post("/demo", status_code=201)
def demo(request: Request, response: Response, db: Db, timezone: str = "UTC", language: Lang = "en"):
    """A private, disposable account filled with clearly labelled sample data."""
    from ..seed.demo import create_demo_user
    rate_limit(f"demo:{client_ip(request)}", 20, 3600)
    user = create_demo_user(db, timezone, language)
    start_session(db, user, request, response, days=1)
    return {"ok": True}


@router.post("/logout")
def logout(request: Request, response: Response, db: Db):
    token = request.cookies.get(COOKIE)
    if token:
        db.execute(delete(UserSession).where(UserSession.token_hash == token_hash(token)))
        db.commit()
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


class ChangePassword(BaseModel):
    current_password: str = Field(max_length=128)
    new_password: str = Field(min_length=10, max_length=128)


@router.post("/change-password")
def change_password(body: ChangePassword, me: Me, db: Db):
    rate_limit(f"password:{me.id}", 10, 900)
    if not verify_password(body.current_password, me.user.password_hash):
        raise ApiError(400, "bad_password", "Your current password is not correct.")
    me.user.password_hash = hash_password(body.new_password)
    db.execute(delete(UserSession).where(UserSession.user_id == me.id, UserSession.id != me.session_id))
    db.commit()
    return {"ok": True}


class Forgot(BaseModel):
    email: EmailStr


@router.post("/forgot")
def forgot(body: Forgot, request: Request, db: Db):
    rate_limit(f"forgot:{client_ip(request)}", 5, 900)
    if not get_settings().email_configured:
        raise ApiError(503, "email_not_configured", "Password reset by email is not set up on this server yet.")
    user = db.scalar(select(User).where(User.email == body.email.lower(), User.is_demo.is_(False)))
    if user:
        link = one_time_link(db, user, "reset", "/reset", 1)
        db.commit()
        deliver(user.email, "Reset your FitNova AI password", "Use this link within 24 hours to choose a new password:", link)
    return {"ok": True}  # the same answer whether or not the account exists


def use_token(db, token: str, purpose: str) -> EmailToken:
    row = db.scalar(select(EmailToken).where(EmailToken.token_hash == token_hash(token), EmailToken.purpose == purpose))
    if not row or row.used_at or row.expires_at < utcnow():
        raise ApiError(410, "link_expired", "This link has expired or has already been used.")
    return row


class Reset(BaseModel):
    token: str = Field(max_length=100)
    new_password: str = Field(min_length=10, max_length=128)


@router.post("/reset")
def reset(body: Reset, request: Request, db: Db):
    rate_limit(f"reset:{client_ip(request)}", 10, 900)
    row = use_token(db, body.token, "reset")
    row.used_at = utcnow()
    db.get(User, row.user_id).password_hash = hash_password(body.new_password)
    db.execute(delete(UserSession).where(UserSession.user_id == row.user_id))
    db.commit()
    return {"ok": True}


@router.get("/consent")
def consent_details(token: str, db: Db):
    user = db.get(User, use_token(db, token, "guardian").user_id)
    return {"child_name": user.profile.full_name, "age": age_on(user.date_of_birth, date.today()),
            "guardian_name": db.get(GuardianConsent, user.id).guardian_name, "status": db.get(GuardianConsent, user.id).status}


class ConsentDecision(BaseModel):
    token: str = Field(max_length=100)
    approve: bool
    confirm_guardian: bool


@router.post("/consent")
def consent_decide(body: ConsentDecision, db: Db):
    row = use_token(db, body.token, "guardian")
    if body.approve and not body.confirm_guardian:
        raise ApiError(422, "confirm_guardian", "Please confirm that you are the parent or legal guardian.")
    consent, user = db.get(GuardianConsent, row.user_id), db.get(User, row.user_id)
    consent.status, consent.decided_at = ("granted" if body.approve else "declined"), utcnow()
    # The guardian keeps this link, so that approval can be withdrawn as easily as it was given.
    row.expires_at = utcnow() + timedelta(days=(ADULT_AGE - age_on(user.date_of_birth, date.today())) * 366)
    user.age_assurance = "guardian_confirmed" if body.approve else "self_declared"
    db.commit()
    return {"status": consent.status}


@router.post("/guardian")
def resend_guardian(body: Guardian, me: Me, db: Db):
    if not me.is_minor:
        raise ApiError(400, "not_needed", "Guardian approval is only needed under 18.")
    if body.email.lower() == me.user.email:
        raise ApiError(422, "guardian_email", "Your guardian's email must be different from yours.")
    rate_limit(f"guardian:{me.id}", 5, 3600)
    return ask_guardian(db, me.user, body)


class DeleteAccount(BaseModel):
    password: str = Field(default="", max_length=128)
    confirm: Literal["DELETE"]


@router.post("/delete-account")
def delete_account(body: DeleteAccount, me: Me, response: Response, db: Db):
    if not me.user.is_demo and not verify_password(body.password, me.user.password_hash):
        raise ApiError(400, "bad_password", "Your password is not correct.")
    paths = list(db.scalars(select(Upload.path).where(Upload.user_id == me.id)))
    db.execute(delete(User).where(User.id == me.id))  # every related table cascades
    db.commit()
    storage.remove_many(paths)
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}
