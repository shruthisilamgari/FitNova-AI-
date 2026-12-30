import base64
import hashlib
import json
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet, InvalidToken

from .config import get_settings

_hasher = PasswordHasher()  # Argon2id with the library's recommended parameters
_DUMMY = _hasher.hash("timing-equaliser")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, stored: str | None) -> bool:
    """Always does the hashing work, so an unknown email takes as long as a wrong password."""
    try:
        _hasher.verify(stored or _DUMMY, password)
        return stored is not None
    except (VerificationError, InvalidHashError):
        return False


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _fernet() -> Fernet:
    digest = hashlib.sha256(b"fitnova-data-key:" + get_settings().effective_secret.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_json(value: dict) -> bytes:
    return _fernet().encrypt(json.dumps(value).encode())


def decrypt_json(blob: bytes) -> dict | None:
    try:
        return json.loads(_fernet().decrypt(blob))
    except InvalidToken:
        return None  # SECRET_KEY changed since this was written
