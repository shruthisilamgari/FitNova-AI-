"""Private image storage with a server-enforced daily allowance.

Files are written under UPLOAD_DIR (or into PostgreSQL when UPLOAD_STORE=database) with random names, re-encoded as WebP (which drops EXIF, including
location) and are only served back to their owner through an authorised endpoint.
"""
import io
import logging
import uuid
from datetime import date

from fastapi import UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, object_session

from ..config import get_settings
from ..errors import ApiError
from ..models import Upload, UploadBlob, UploadUsage, utcnow
from .plans import TIERS, tier_of

log = logging.getLogger("fitnova.storage")
FORMATS = {"JPEG", "PNG", "WEBP"}
MAX_PIXELS = 60_000_000
MAX_SIDE = 2048
Image.MAX_IMAGE_PIXELS = MAX_PIXELS


def usage(db: Session, user_id, day: date) -> dict:
    limits = TIERS[tier_of(db, user_id)]
    used = db.scalar(select(UploadUsage.bytes).where(UploadUsage.user_id == user_id, UploadUsage.day == day)) or 0
    stored = db.scalar(select(func.coalesce(func.sum(Upload.stored_bytes), 0)).where(Upload.user_id == user_id))
    daily = get_settings().daily_upload_bytes
    return {"used_today": used, "daily_limit": daily, "left_today": max(0, daily - used), "stored": int(stored),
            "storage_limit": limits["storage_bytes"], "file_limit": limits["file_bytes"]}


def reserve(db: Session, user_id, day: date, size: int) -> None:
    """Atomically add to today's total. The WHERE clause makes two simultaneous uploads unable to overshoot."""
    daily = get_settings().daily_upload_bytes
    if size > daily:
        raise ApiError(413, "daily_quota", "This would go over today's upload allowance.")
    row = insert(UploadUsage).values(user_id=user_id, day=day, bytes=size)
    row = row.on_conflict_do_update(index_elements=["user_id", "day"], set_={"bytes": UploadUsage.bytes + size},
                                    where=UploadUsage.bytes + size <= daily)
    if db.scalar(row.returning(UploadUsage.bytes)) is None:
        db.rollback()
        raise ApiError(413, "daily_quota", "You have used today's 1.22 GB upload allowance. It resets at midnight.")


def read_limited(file: UploadFile, limit: int) -> bytes:
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise ApiError(413, "file_too_large", "Please choose a file smaller than {n} MB.", params={"n": limit // 1_000_000})
    if not data:
        raise ApiError(422, "empty_file", "That file is empty.")
    return data


def clean_image(data: bytes) -> tuple[bytes, int, int]:
    try:
        with Image.open(io.BytesIO(data)) as probe:
            if probe.format not in FORMATS:
                raise ApiError(415, "bad_image", "Please use a JPEG, PNG or WebP image.")
            probe.verify()
        with Image.open(io.BytesIO(data)) as img:
            img = ImageOps.exif_transpose(img)
            img.thumbnail((MAX_SIDE, MAX_SIDE))
            img = img.convert("RGBA" if "A" in img.getbands() else "RGB")
            out = io.BytesIO()
            img.save(out, "WEBP", quality=82, method=4)
            return out.getvalue(), img.width, img.height
    except ApiError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning, OSError, SyntaxError, ValueError):
        raise ApiError(415, "bad_image", "That file could not be read as a JPEG, PNG or WebP image.")


def save_image(db: Session, user_id, day: date, file: UploadFile, purpose: str) -> Upload:
    stats = usage(db, user_id, day)
    data = read_limited(file, stats["file_limit"])
    reserve(db, user_id, day, len(data))
    cleaned, width, height = clean_image(data)
    if stats["stored"] + len(cleaned) > stats["storage_limit"]:
        raise ApiError(413, "storage_full", "Your plan's storage is full. Delete some uploads and try again.")
    name = f"{uuid.uuid4().hex}.webp"
    path = f"{name[:2]}/{name}"
    row = Upload(user_id=user_id, purpose=purpose, original_name=(file.filename or "image")[-160:], mime="image/webp",
                 received_bytes=len(data), stored_bytes=len(cleaned), width=width, height=height,
                 path=path, consented_at=utcnow())
    db.add(row)
    db.flush()
    if get_settings().upload_store == "database":
        db.add(UploadBlob(upload_id=row.id, data=cleaned))
    else:
        target = get_settings().upload_dir / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(cleaned)
    return row


def read(row: Upload) -> bytes:
    """Looks in both places, so pictures stay readable after UPLOAD_STORE changes. Raises FileNotFoundError if it is gone."""
    stored = object_session(row).get(UploadBlob, row.id)
    return stored.data if stored else (get_settings().upload_dir / row.path).read_bytes()


def remove_many(paths: list[str]) -> None:
    for path in paths:
        try:
            (get_settings().upload_dir / path).unlink(missing_ok=True)
        except OSError as exc:
            log.warning("could not remove an upload: %s", type(exc).__name__)
