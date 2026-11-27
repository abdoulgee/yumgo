"""Password hashing, access tokens, refresh tokens and CSRF tokens."""

import hashlib
import hmac
import secrets
import uuid
from datetime import timedelta

import bcrypt
import jwt
from jwt.exceptions import InvalidTokenError

from app.config import settings
from app.core.timeutils import utcnow

# bcrypt silently truncates anything past 72 bytes, so reject it loudly instead.
BCRYPT_MAX_BYTES = 72


# ---------------------------------------------------------------------------
# Passwords
# ---------------------------------------------------------------------------


def hash_password(plain_password: str) -> str:
    password_bytes = plain_password.encode("utf-8")
    if len(password_bytes) > BCRYPT_MAX_BYTES:
        raise ValueError("Password must be 72 bytes or fewer.")
    return bcrypt.hashpw(password_bytes, bcrypt.gensalt(rounds=12)).decode("utf-8")


def _build_dummy_hash() -> str:
    """A throwaway hash used to keep failed-login timing constant.

    Verifying against it costs the same as verifying a real account, so the
    response time does not leak whether a username exists.
    """
    return bcrypt.hashpw(b"yumgo-nonexistent-account", bcrypt.gensalt(rounds=12)).decode("utf-8")


DUMMY_PASSWORD_HASH = _build_dummy_hash()


def verify_password(plain_password: str, hashed_password: str) -> bool:
    password_bytes = plain_password.encode("utf-8")
    if len(password_bytes) > BCRYPT_MAX_BYTES:
        return False
    try:
        return bcrypt.checkpw(password_bytes, hashed_password.encode("utf-8"))
    except ValueError:
        # Malformed hash in the database — treat as a failed login, never a 500.
        return False


# ---------------------------------------------------------------------------
# Access tokens
# ---------------------------------------------------------------------------


def create_access_token(subject: str | int) -> tuple[str, int]:
    """Return `(token, lifetime_in_seconds)` for the given user id."""
    expires_delta = timedelta(minutes=settings.access_token_expire_minutes)
    issued_at = utcnow()

    payload = {
        "sub": str(subject),
        "iat": issued_at,
        "exp": issued_at + expires_delta,
        "type": "access",
    }
    token = jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)
    return token, int(expires_delta.total_seconds())


def decode_access_token(token: str) -> dict | None:
    """Return the token payload, or `None` if it is invalid or expired."""
    return _decode(token, "access")


# ---------------------------------------------------------------------------
# WebSocket tickets
# ---------------------------------------------------------------------------


def create_ws_ticket(user_id: int, escrow_id: uuid.UUID) -> tuple[str, int]:
    """A short-lived credential scoped to one chat room.

    Browsers cannot set headers on a WebSocket handshake, so the credential
    has to travel in the URL — where it lands in access logs. This one expires
    in about a minute and is useless anywhere but its own escrow.
    """
    expires_delta = timedelta(seconds=settings.ws_ticket_expire_seconds)
    issued_at = utcnow()

    payload = {
        "sub": str(user_id),
        "escrow": str(escrow_id),
        "iat": issued_at,
        "exp": issued_at + expires_delta,
        "type": "ws",
    }
    token = jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)
    return token, int(expires_delta.total_seconds())


def decode_ws_ticket(token: str, escrow_id: str) -> int | None:
    """Validate a ticket against the room it is being used on.

    Returns the user id, or None. The escrow is checked here rather than by
    the caller so a ticket can never be replayed against a different room.
    """
    payload = _decode(token, "ws")
    if payload is None:
        return None
    if payload.get("escrow") != str(escrow_id):
        return None
    subject = payload.get("sub")
    if subject is None or not str(subject).isdigit():
        return None
    return int(subject)


def _decode(token: str, expected_type: str) -> dict | None:
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
    except InvalidTokenError:
        return None
    if payload.get("type") != expected_type:
        return None
    return payload


# ---------------------------------------------------------------------------
# Refresh tokens
# ---------------------------------------------------------------------------


def generate_refresh_token() -> str:
    """An opaque 256-bit secret. Not a JWT: it carries no claims of its own."""
    return secrets.token_urlsafe(32)


def hash_refresh_token(token: str) -> str:
    """SHA-256, not bcrypt.

    The token is already 256 bits of entropy, so there is nothing to brute
    force — and refresh happens on a timer, where a deliberately slow hash
    would be a self-inflicted denial of service.
    """
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# CSRF
# ---------------------------------------------------------------------------


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def csrf_tokens_match(cookie_value: str | None, header_value: str | None) -> bool:
    """Double-submit check, compared in constant time."""
    if not cookie_value or not header_value:
        return False
    return hmac.compare_digest(cookie_value, header_value)
