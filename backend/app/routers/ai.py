import json
import re
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from ..db import new_session
from ..deps import Db, Guarded, Me, rate_limit
from ..errors import ApiError, not_found
from ..models import Conversation, Exercise, Message, Upload, VideoGuide, utcnow
from ..services import plans, rag, storage, youtube
from ..services.ai import companion, providers, safety, tools
from ..services.nutrition import avoided

router = APIRouter(prefix="/api/ai", tags=["ai"])


@router.get("/status")
def status(me: Me):
    return providers.status()


# ------------------------------------------------------------------ companion
class Ask(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    conversation_id: UUID | None = None


def own_conversation(db, me, conversation_id: UUID) -> Conversation:
    c = db.get(Conversation, conversation_id)
    if not c or c.user_id != me.id:
        raise not_found("That conversation")
    return c


def message_view(m: Message) -> dict:
    return {"id": m.id, "role": m.role, "content": m.content, "provider": m.provider, "sources": m.sources, "created_at": m.created_at}


@router.get("/conversations")
def conversations(me: Me, db: Db):
    rows = db.scalars(select(Conversation).where(Conversation.user_id == me.id).order_by(Conversation.updated_at.desc()).limit(40))
    return [{"id": c.id, "title": c.title, "updated_at": c.updated_at} for c in rows]


@router.get("/conversations/{conversation_id}")
def conversation(conversation_id: UUID, me: Me, db: Db):
    c = own_conversation(db, me, conversation_id)
    rows = db.scalars(select(Message).where(Message.conversation_id == c.id).order_by(Message.id))
    return {"id": c.id, "title": c.title, "messages": [message_view(m) for m in rows]}


@router.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: UUID, me: Me, db: Db):
    db.delete(own_conversation(db, me, conversation_id))
    db.commit()
    return {"ok": True}


@router.post("/chat")
def chat(body: Ask, me: Guarded, db: Db):
    """Streams newline-separated JSON: start, then text pieces, then done or error."""
    rate_limit(f"chat:{me.id}", 20, 60)
    question, language = body.message.strip(), me.profile.language
    prepared = safety.screen(question, minor=me.is_minor)
    if not prepared:  # safety answers are never held back by a daily limit
        plans.spend(db, me.id, me.today, "chat")
    if body.conversation_id:
        c = own_conversation(db, me, body.conversation_id)
    else:
        c = Conversation(user_id=me.id, title=question[:80])
        db.add(c)
        db.flush()
    past = list(db.scalars(select(Message).where(Message.conversation_id == c.id).order_by(Message.id.desc()).limit(6)))[::-1]
    history = [{"role": m.role, "content": m.content[:700]} for m in past]
    db.add(Message(conversation_id=c.id, role="user", content=question))
    c.updated_at = utcnow()
    docs = [] if prepared else companion.retrieve(db, me, question)
    request = None if prepared else companion.build_request(db, me, language, question, history, docs)
    db.commit()
    sources = [{"title": d.title, "link": d.link, "kind": d.kind} for d in docs if d.link]
    conversation_id, user_id, today, avoid = c.id, me.id, me.today, avoided(me.profile)

    def events():
        def line(kind: str, **data) -> str:
            return json.dumps({"type": kind, **data}, ensure_ascii=False, default=str) + "\n"

        yield line("start", conversation_id=conversation_id, sources=sources)
        parts, label, problem = [], "", None
        if prepared:
            label = "safety"
            parts.append(safety.reply(prepared, language))
            yield line("text", text=parts[0])
        else:
            try:
                for label, text in providers.stream(request):
                    parts.append(text)
                    yield line("text", text=text)
            except providers.AiUnavailable as exc:
                problem = exc
                if not parts and (fallback := companion.library_answer(docs, language)):
                    label, problem = "library", None
                    parts.append(fallback)
                    yield line("text", text=fallback)
        answer = "".join(parts).strip()
        flagged = [] if label in ("safety", "library") else safety.allergens_mentioned(answer, avoid)
        # The request's own database session may be closed by now, so saving uses a new one.
        with new_session() as own:
            message_id = None
            if answer:
                m = Message(conversation_id=conversation_id, role="assistant", content=answer, provider=label, sources=sources)
                own.add(m)
                own.flush()
                message_id = m.id
            if not answer or label == "library":
                plans.refund(own, user_id, today, "chat")
            own.commit()
        if problem:
            yield line("error", code=problem.code, message=problem.message)
        else:
            yield line("done", id=message_id, provider=label, allergens=flagged)

    return StreamingResponse(events(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@router.get("/search")
def search(me: Me, db: Db, q: str = ""):
    """What the companion would look up for these words."""
    return [{"title": d.title, "kind": d.kind, "link": d.link} for d in companion.retrieve(db, me, q[:300], 6)]


# ------------------------------------------------------------------ food scanner
class Scan(BaseModel):
    upload_id: UUID


@router.post("/scan")
def scan(body: Scan, me: Guarded, db: Db):
    up = db.get(Upload, body.upload_id)
    if not up or up.user_id != me.id:
        raise not_found("That photo")
    if not providers.available("vision"):
        raise providers.AiUnavailable("No AI model that can read pictures is connected.", "vision_unavailable")
    plans.spend(db, me.id, me.today, "photo")
    try:
        result, label = tools.scan_meal(db, storage.read(up), me.profile.language, not me.is_minor)
    except ApiError:
        plans.refund(db, me.id, me.today, "photo")
        raise
    named = " . ".join(f"{i['name']} {' '.join(i['ingredients'])}" for i in result["items"])
    return {**result, "provider": label, "allergens": safety.allergens_mentioned(named, avoided(me.profile))}


# ------------------------------------------------------------------ video guides
class VideoLink(BaseModel):
    url: str = Field(max_length=400)


class Explain(BaseModel):
    url: str = Field("", max_length=400)
    transcript: str = Field("", max_length=60000)


def guide_view(g: VideoGuide) -> dict:
    return {"id": g.id, "video_id": g.video_id, "title": g.title, "channel": g.channel, "basis": g.basis, "provider": g.provider,
            "guide": g.guide, "created_at": g.created_at}


# Words that say little about which exercise is meant.
VAGUE = {"bodyweight", "pose", "stretch", "exercise", "workout", "the", "to", "and", "with", "on", "in", "of", "a"}


def name_words(text: str) -> set[str]:
    """Compares names loosely: "Push-ups", "push up" and "Push-up" are one word, and plurals count as singular."""
    words = re.findall(r"[a-z]+", re.sub(r"\b([a-z]+)[ -]ups?\b", r"\1up", text.lower()))
    return {re.sub(r"(?<=ch)es$|(?<=sh)es$|(?<!s)s$", "", w) for w in words} - VAGUE


def library_match(db, me, text: str) -> Exercise | None:
    """The exercise a video title is about, or none. A name that fits with the fewest words left over wins ("Squats for beginners" is the plain
    squat, not the sumo squat), then the one that needs less equipment and the easier one. Other titles need a clear hit in the library search."""
    title, named = name_words(text), []
    for e in db.scalars(select(Exercise).where(Exercise.min_age <= me.age)):
        words = name_words(e.name.split("(")[0])
        kind = name_words(e.name.split("(")[0].split()[-1])  # the last word says what it is: squat, press, curl
        if words & title and (words <= title or kind and kind <= title):
            named.append((len(words - title), -len(words & title), len(set(e.equipment) - {"mat"}), e.level, e.slug, e))
    if named:
        return min(named)[-1]
    hits = rag.get_index(db).search(text, 1, lambda d: d.kind == "exercise" and d.min_age <= me.age)
    return db.get(Exercise, hits[0][0].ref) if hits and hits[0][1] > 9 else None


@router.post("/video/check")
def check_video(body: VideoLink, me: Me, db: Db):
    meta = youtube.metadata(youtube.video_id(body.url))
    match = library_match(db, me, meta["title"]) if meta["title"] else None
    limits = plans.TIERS[plans.tier_of(db, me.id)]
    return {**meta, "can_watch": bool(limits["video_watch"] and providers.available("video")), "watch_ready": bool(providers.available("video")),
            "can_explain": bool(limits["video"] and providers.available()),
            "library": {"slug": match.slug, "name": match.name, "guide": tools.library_guide(match)} if match else None}


def keep_guide(db, me, **values) -> dict:
    row = VideoGuide(user_id=me.id, **values)
    db.add(row)
    db.commit()
    return guide_view(row)


@router.post("/video/explain", status_code=201)
def explain(body: Explain, me: Guarded, db: Db):
    vid = youtube.video_id(body.url) if body.url else ""
    transcript = body.transcript.strip()
    if not vid and not transcript:
        raise ApiError(422, "nothing_to_explain", "Please add a YouTube link or a transcript.")
    if transcript and len(transcript) < 80:
        raise ApiError(422, "short_transcript", "That transcript is too short to explain. Please paste the full text.")
    if not transcript:
        plans.require(db, me.id, "video_watch")
        if not providers.available("video"):
            raise providers.AiUnavailable("No AI model that can watch videos is connected. Please paste the transcript instead.", "video_unavailable")
    elif not providers.available():
        raise providers.AiUnavailable()
    meta = youtube.metadata(vid) if vid else {"title": "", "channel": ""}
    if vid and not transcript and meta.get("found") is False:
        raise ApiError(422, "video_private", "This video is private, removed or cannot be shown elsewhere, so FitNova cannot study it.")
    plans.spend(db, me.id, me.today, "video")
    try:
        media = None if transcript else providers.Media("video/mp4", uri=f"https://www.youtube.com/watch?v={vid}")
        guide, label = tools.explain_video("transcript" if transcript else "video", me.profile.language, me.is_minor, transcript=transcript, media=media)
    except ApiError:
        plans.refund(db, me.id, me.today, "video")
        raise
    return keep_guide(db, me, video_id=vid, title=meta["title"] or guide["name"], channel=meta["channel"],
                      basis="transcript" if transcript else "video", provider=label, guide=guide)


VIDEO_TYPES = {"video/mp4", "video/webm", "video/quicktime"}


@router.post("/video/upload", status_code=201)
def explain_upload(me: Guarded, db: Db, file: Annotated[UploadFile, File()], consent: Annotated[bool, Form()] = False):
    """Study a short clip the member owns. The clip goes to the AI provider for this one request and is not stored."""
    if not consent:
        raise ApiError(422, "consent_required", "Please agree to how this video will be used before uploading it.")
    if file.content_type not in VIDEO_TYPES:
        raise ApiError(415, "bad_video", "Please use an MP4, WebM or MOV video.")
    plans.require(db, me.id, "video_watch")
    if not providers.available("video"):
        raise providers.AiUnavailable("No AI model that can watch videos is connected. Please paste the transcript instead.", "video_unavailable")
    data = storage.read_limited(file, 14_000_000)
    storage.reserve(db, me.id, me.today, len(data))
    plans.spend(db, me.id, me.today, "video")
    try:
        guide, label = tools.explain_video("video", me.profile.language, me.is_minor, media=providers.Media(file.content_type, data))
    except ApiError:
        plans.refund(db, me.id, me.today, "video")
        raise
    return keep_guide(db, me, title=guide["name"], basis="upload", provider=label, guide=guide)


@router.get("/video")
def saved_guides(me: Me, db: Db):
    return [guide_view(g) for g in db.scalars(select(VideoGuide).where(VideoGuide.user_id == me.id).order_by(VideoGuide.created_at.desc()).limit(20))]


@router.delete("/video/{guide_id}")
def delete_guide(guide_id: UUID, me: Me, db: Db):
    if not db.execute(delete(VideoGuide).where(VideoGuide.id == guide_id, VideoGuide.user_id == me.id)).rowcount:
        raise not_found("That guide")
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ translation of recipes and exercises
class Translate(BaseModel):
    kind: Literal["recipe", "exercise"]
    slug: str = Field(max_length=90)


@router.post("/translate")
def translate(body: Translate, me: Guarded, db: Db):
    """Translate library text into the member's language. The result is cached, so each item is only done once."""
    from .movement import ex_detail
    from .recipes import detail, find
    language = me.profile.language
    if language == "en":
        raise ApiError(422, "already_english", "This is already in English.")
    if body.kind == "recipe":
        r = detail(find(db, me, body.slug), me, set())
        parts = {"summary": [r["summary"]], "ingredients": [i["label"] for i in r["ingredients"]], "steps": r["steps"], "swaps": r["swaps"],
                 "serving_note": [r["serving_note"]] if r["serving_note"] else []}
    else:
        e = db.get(Exercise, body.slug)
        if not e or e.min_age > me.age:
            raise not_found("That exercise")
        d = ex_detail(e)
        parts = {k: d[k] if isinstance(d[k], list) else [d[k]] for k in
                 ("summary", "start", "steps", "inhale", "exhale", "cues", "mistakes", "benefits", "easier", "harder", "safety")}
    texts = [t for group in parts.values() for t in group]
    row = tools.cached_translation(db, texts, language)
    if row is None:
        if not providers.available():
            raise providers.AiUnavailable()
        plans.spend(db, me.id, me.today, "translate")
        try:
            row = tools.translate(db, texts, language)
        except ApiError:
            plans.refund(db, me.id, me.today, "translate")
            raise
    out, at = {}, 0
    for key, group in parts.items():
        out[key] = row.payload["texts"][at:at + len(group)]
        at += len(group)
    return {"language": language, "provider": row.provider, "parts": out}

